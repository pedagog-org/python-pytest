//! Spike probe: loads libclang at run time (clang-sys `runtime`), parses a test file and
//! reports what the rewriter would need, construct by construct.
//!
//! probe version
//! probe constructs <test.cpp> <interface.hpp> [clang args...]
//! probe headers <file.cpp> [clang args...]
//! probe time <test.cpp> <repeat> [clang args...]

use clang_sys::*;
use std::ffi::{CStr, CString};
use std::os::raw::{c_int, c_uint};
use std::path::{Path, PathBuf};
use std::time::Instant;

const MIN_MAJOR: u32 = 15;

fn s(x: CXString) -> String {
    unsafe {
        let p = clang_getCString(x);
        let out = if p.is_null() { String::new() } else { CStr::from_ptr(p).to_string_lossy().into_owned() };
        clang_disposeString(x);
        out
    }
}

/// Loads libclang and checks its version; the error says what to install.
fn load() -> Result<(String, String), String> {
    clang_sys::load().map_err(|e| format!("libclang not found: {e}\n  install libclang1-15 and libclang-common-15-dev (or set LIBCLANG_PATH)"))?;
    let lib = clang_sys::get_library().expect("loaded");
    let path = lib.path().display().to_string();
    let version = unsafe { s(clang_getClangVersion()) };
    let major = parse_major(&version)
        .ok_or_else(|| format!("can't read libclang's version from {version:?} ({path})"))?;
    if major < MIN_MAJOR {
        return Err(format!(
            "libclang {major} at {path} is too old: pedagog needs {MIN_MAJOR} or later ({version})"
        ));
    }
    Ok((path, version))
}

fn parse_major(version: &str) -> Option<u32> {
    let rest = &version[version.find("version ")? + "version ".len()..];
    rest.split('.').next()?.parse().ok()
}

struct Tu {
    index: CXIndex,
    tu: CXTranslationUnit,
}

impl Drop for Tu {
    fn drop(&mut self) {
        unsafe {
            clang_disposeTranslationUnit(self.tu);
            clang_disposeIndex(self.index);
        }
    }
}

fn parse(file: &Path, args: &[String], detailed: bool) -> Result<Tu, String> {
    let cfile = CString::new(file.to_str().unwrap()).unwrap();
    let cargs: Vec<CString> = args.iter().map(|a| CString::new(a.as_str()).unwrap()).collect();
    let argv: Vec<*const std::os::raw::c_char> = cargs.iter().map(|a| a.as_ptr()).collect();
    let mut options = CXTranslationUnit_None;
    if detailed {
        options |= CXTranslationUnit_DetailedPreprocessingRecord;
    }
    unsafe {
        let index = clang_createIndex(0, 0);
        let mut tu = std::ptr::null_mut();
        let err = clang_parseTranslationUnit2(
            index,
            cfile.as_ptr(),
            argv.as_ptr(),
            argv.len() as c_int,
            std::ptr::null_mut(),
            0,
            options,
            &mut tu,
        );
        if err != CXError_Success {
            clang_disposeIndex(index);
            return Err(format!("parse failed: CXErrorCode {err}"));
        }
        Ok(Tu { index, tu })
    }
}

/// Diagnostics: (errors, warnings, the first few errors formatted).
fn diagnostics(tu: &Tu) -> (usize, usize, Vec<String>) {
    let (mut errors, mut warnings, mut first) = (0, 0, vec![]);
    unsafe {
        for i in 0..clang_getNumDiagnostics(tu.tu) {
            let d = clang_getDiagnostic(tu.tu, i);
            let sev = clang_getDiagnosticSeverity(d);
            if sev >= CXDiagnostic_Error {
                errors += 1;
                let max = std::env::var("PROBE_MAX_DIAG").ok().and_then(|v| v.parse().ok()).unwrap_or(8);
                if first.len() < max {
                    first.push(s(clang_formatDiagnostic(d, clang_defaultDiagnosticDisplayOptions())));
                }
            } else if sev == CXDiagnostic_Warning {
                warnings += 1;
            }
            clang_disposeDiagnostic(d);
        }
    }
    (errors, warnings, first)
}

#[derive(Clone, Copy, Debug, PartialEq)]
struct Loc {
    line: u32,
    col: u32,
    offset: u32,
}

#[derive(Clone)]
struct FileLoc {
    file: String,
    loc: Loc,
}

fn file_name(f: CXFile) -> String {
    if f.is_null() {
        return String::new();
    }
    let name = unsafe { s(clang_getFileName(f)) };
    std::fs::canonicalize(&name).map(|p| p.display().to_string()).unwrap_or(name)
}

fn expansion(l: CXSourceLocation) -> FileLoc {
    let (mut f, mut line, mut col, mut off) = (std::ptr::null_mut(), 0, 0, 0);
    unsafe { clang_getExpansionLocation(l, &mut f, &mut line, &mut col, &mut off) };
    FileLoc { file: file_name(f), loc: Loc { line, col, offset: off } }
}

fn spelling(l: CXSourceLocation) -> FileLoc {
    let (mut f, mut line, mut col, mut off) = (std::ptr::null_mut(), 0, 0, 0);
    unsafe { clang_getSpellingLocation(l, &mut f, &mut line, &mut col, &mut off) };
    FileLoc { file: file_name(f), loc: Loc { line, col, offset: off } }
}

fn file_loc(l: CXSourceLocation) -> FileLoc {
    file_loc_raw(l).0
}

/// The file location: the spelling for text in a macro argument, the expansion for text
/// from a macro's body. That's where the author wrote it.
fn file_loc_raw(l: CXSourceLocation) -> (FileLoc, CXFile) {
    let (mut f, mut line, mut col, mut off) = (std::ptr::null_mut(), 0, 0, 0);
    unsafe { clang_getFileLocation(l, &mut f, &mut line, &mut col, &mut off) };
    (FileLoc { file: file_name(f), loc: Loc { line, col, offset: off } }, f)
}

/// A cursor's extent in file locations. clang_getCursorExtent's expansion locations
/// collapse everything inside a macro argument onto the macro's name.
fn file_range(tu: &Tu, c: CXCursor) -> CXSourceRange {
    unsafe {
        let r = clang_getCursorExtent(c);
        let (a, fa) = file_loc_raw(clang_getRangeStart(r));
        let (b, fb) = file_loc_raw(clang_getRangeEnd(r));
        if fa.is_null() || fa != fb {
            return r;
        }
        clang_getRange(
            clang_getLocationForOffset(tu.tu, fa, a.loc.offset),
            clang_getLocationForOffset(tu.tu, fb, b.loc.offset),
        )
    }
}

struct Node {
    cursor: CXCursor,
    kind: CXCursorKind,
    parent: Option<usize>,
    children: Vec<usize>,
    depth: usize,
}

extern "C" fn collect(c: CXCursor, _parent: CXCursor, data: CXClientData) -> CXChildVisitResult {
    let v = unsafe { &mut *(data as *mut Vec<CXCursor>) };
    v.push(c);
    CXChildVisit_Continue
}

fn children(c: CXCursor) -> Vec<CXCursor> {
    let mut v: Vec<CXCursor> = vec![];
    unsafe { clang_visitChildren(c, collect, &mut v as *mut _ as CXClientData) };
    v
}

/// Every cursor under the top-level declarations located in `files`, as a tree.
fn walk(tu: &Tu, files: &[String]) -> (Vec<Node>, Vec<CXCursor>) {
    let mut nodes = vec![];
    let mut macros = vec![];
    let root = unsafe { clang_getTranslationUnitCursor(tu.tu) };
    for top in children(root) {
        let at = expansion(unsafe { clang_getCursorLocation(top) });
        if !files.contains(&at.file) {
            continue;
        }
        let kind = unsafe { clang_getCursorKind(top) };
        if kind == CXCursor_MacroExpansion {
            macros.push(top);
            continue;
        }
        if kind == CXCursor_MacroDefinition || kind == CXCursor_InclusionDirective {
            continue;
        }
        add(&mut nodes, top, None, 0);
    }
    (nodes, macros)
}

fn add(nodes: &mut Vec<Node>, c: CXCursor, parent: Option<usize>, depth: usize) -> usize {
    let id = nodes.len();
    nodes.push(Node { cursor: c, kind: unsafe { clang_getCursorKind(c) }, parent, children: vec![], depth });
    for child in children(c) {
        let cid = add(nodes, child, Some(id), depth + 1);
        nodes[id].children.push(cid);
    }
    id
}

fn kind_name(k: CXCursorKind) -> String {
    unsafe { s(clang_getCursorKindSpelling(k)) }
}

fn spelling_of(c: CXCursor) -> String {
    unsafe { s(clang_getCursorSpelling(c)) }
}

fn extent(c: CXCursor) -> (FileLoc, FileLoc) {
    let r = unsafe { clang_getCursorExtent(c) };
    unsafe { (file_loc(clang_getRangeStart(r)), file_loc(clang_getRangeEnd(r))) }
}

fn expansion_extent(c: CXCursor) -> (FileLoc, FileLoc) {
    let r = unsafe { clang_getCursorExtent(c) };
    unsafe { (expansion(clang_getRangeStart(r)), expansion(clang_getRangeEnd(r))) }
}

fn tokens(tu: &Tu, range: CXSourceRange) -> Vec<(String, u32)> {
    let mut toks: *mut CXToken = std::ptr::null_mut();
    let mut n: c_uint = 0;
    let mut out = vec![];
    unsafe {
        clang_tokenize(tu.tu, range, &mut toks, &mut n);
        for i in 0..n as usize {
            let t = *toks.add(i);
            let text = s(clang_getTokenSpelling(tu.tu, t));
            let at = file_loc(clang_getRangeStart(clang_getTokenExtent(tu.tu, t)));
            out.push((text, at.loc.offset));
        }
        if !toks.is_null() {
            clang_disposeTokens(tu.tu, toks, n);
        }
    }
    out
}

/// The operator of a BinaryOperator/CompoundAssignOperator, from tokens: the first
/// token at or after the end of the left operand (libclang 15 has no
/// clang_getCursorBinaryOperatorKind; that's 17).
fn binary_operator(tu: &Tu, nodes: &[Node], id: usize) -> Option<String> {
    let lhs = *nodes[id].children.first()?;
    let lhs_end = extent(nodes[lhs].cursor).1.loc.offset;
    let toks = tokens(tu, file_range(tu, nodes[id].cursor));
    toks.into_iter().find(|(_, off)| *off >= lhs_end).map(|(t, _)| t)
}

fn unary_operator(tu: &Tu, nodes: &[Node], id: usize) -> Option<String> {
    let operand = *nodes[id].children.first()?;
    let op_start = extent(nodes[operand].cursor).0.loc.offset;
    let toks = tokens(tu, file_range(tu, nodes[id].cursor));
    let first = toks.first()?;
    if first.1 < op_start { Some(first.0.clone()) } else { toks.last().map(|(t, _)| format!("{t} (postfix)")) }
}

struct Decl {
    kind: String,
    name: String,
    at: String,
    canonical_at: String,
    in_interface: bool,
    parent: String,
    template: String,
}

fn referenced(c: CXCursor, interface: &[String]) -> Option<Decl> {
    unsafe {
        let r = clang_getCursorReferenced(c);
        if clang_Cursor_isNull(r) != 0 || clang_isInvalid(clang_getCursorKind(r)) != 0 {
            return None;
        }
        // A function template's specialization sits at the definition it was instantiated
        // from (avl.tpp); its template's first declaration is the interface's.
        let tmpl = clang_getSpecializedCursorTemplate(r);
        let decl = if clang_Cursor_isNull(tmpl) == 0 { tmpl } else { r };
        let canon = clang_getCanonicalCursor(decl);
        let at = spelling(clang_getCursorLocation(r));
        let cat = spelling(clang_getCursorLocation(canon));
        let parent = clang_getCursorSemanticParent(r);
        Some(Decl {
            kind: kind_name(clang_getCursorKind(r)),
            name: spelling_of(r),
            at: format!("{}:{}", short(&at.file), at.loc.line),
            canonical_at: format!("{}:{}", short(&cat.file), cat.loc.line),
            in_interface: interface.contains(&cat.file),
            parent: format!("{} {}", kind_name(clang_getCursorKind(parent)), spelling_of(parent)),
            template: if clang_Cursor_isNull(tmpl) != 0 {
                "-".into()
            } else {
                let t = spelling(clang_getCursorLocation(tmpl));
                format!("{} {} @{}:{}", kind_name(clang_getCursorKind(tmpl)), spelling_of(tmpl), short(&t.file), t.loc.line)
            },
        })
    }
}

fn short(p: &str) -> String {
    Path::new(p).file_name().map(|f| f.to_string_lossy().into_owned()).unwrap_or_else(|| p.into())
}

fn type_info(c: CXCursor) -> String {
    unsafe {
        let t = clang_getCursorType(c);
        if t.kind == CXType_Invalid {
            return String::new();
        }
        let canon = clang_getCanonicalType(t);
        format!(
            "type `{}` ({}), canonical `{}`",
            s(clang_getTypeSpelling(t)),
            s(clang_getTypeKindSpelling(t.kind)),
            s(clang_getTypeSpelling(canon))
        )
    }
}

/// The check macro (and argument number) a cursor's text sits in, if any.
fn in_macro(tu: &Tu, macros: &[CXCursor], c: CXCursor) -> Option<String> {
    let loc = unsafe { clang_getCursorLocation(c) };
    let sp = spelling(loc);
    let ex = expansion(loc);
    for &m in macros {
        let (a, b) = extent(m);
        if a.file != sp.file || sp.loc.offset < a.loc.offset || sp.loc.offset > b.loc.offset {
            continue;
        }
        let toks = tokens(tu, unsafe { clang_getCursorExtent(m) });
        let (mut depth, mut arg) = (0, 0usize);
        for (t, off) in &toks {
            if *off > sp.loc.offset {
                break;
            }
            match t.as_str() {
                "(" | "[" | "{" => depth += 1,
                ")" | "]" | "}" => depth -= 1,
                "," if depth == 1 => arg += 1,
                _ => {}
            }
        }
        let how = if sp.loc.offset == ex.loc.offset { "expansion==spelling" } else { "spelled in macro arg" };
        return Some(format!("{} arg #{} ({how})", spelling_of(m), arg));
    }
    None
}

fn describe(tu: &Tu, nodes: &[Node], macros: &[CXCursor], interface: &[String], id: usize) -> String {
    let n = &nodes[id];
    let c = n.cursor;
    let (a, b) = extent(c);
    let (xa, xb) = expansion_extent(c);
    let text: Vec<String> = tokens(tu, file_range(tu, c)).into_iter().map(|t| t.0).collect();
    let mut text = text.join(" ");
    if text.len() > 60 {
        text = format!("{}...", &text[..text.char_indices().nth(57).map_or(text.len(), |x| x.0)]);
    }
    let mut out = format!(
        "{} `{}` file extent {}:{}:{}-{}:{} (expansion extent {}:{}-{}:{}) text `{}`",
        kind_name(n.kind),
        spelling_of(c),
        short(&a.file),
        a.loc.line,
        a.loc.col,
        b.loc.line,
        b.loc.col,
        xa.loc.line,
        xa.loc.col,
        xb.loc.line,
        xb.loc.col,
        text
    );
    let ti = type_info(c);
    if !ti.is_empty() {
        out += &format!("\n      {ti}");
    }
    if n.kind == CXCursor_BinaryOperator || n.kind == CXCursor_CompoundAssignOperator {
        out += &format!("\n      operator from tokens: {:?}", binary_operator(tu, nodes, id));
    }
    if n.kind == CXCursor_UnaryOperator {
        out += &format!("\n      operator from tokens: {:?}", unary_operator(tu, nodes, id));
    }
    if let Some(d) = referenced(c, interface) {
        out += &format!(
            "\n      refers to {} `{}` at {} (first declaration, via its template if any: {}) -> interface: {}\n      semantic parent: {}; specialized from: {}",
            d.kind, d.name, d.at, d.canonical_at, if d.in_interface { "YES" } else { "no" }, d.parent, d.template
        );
        if n.kind == CXCursor_CallExpr {
            let r = unsafe { clang_getCursorReferenced(c) };
            let rt = unsafe { clang_getCursorResultType(r) };
            if rt.kind != CXType_Invalid {
                out += &format!(
                    "\n      declared result type `{}` ({})",
                    unsafe { s(clang_getTypeSpelling(rt)) },
                    unsafe { s(clang_getTypeKindSpelling(rt.kind)) }
                );
            }
        }
    }
    if let Some(m) = in_macro(tu, macros, c) {
        out += &format!("\n      inside macro {m}");
    }
    out
}

fn construct_markers(file: &Path) -> Vec<(u32, String, String)> {
    let text = std::fs::read_to_string(file).unwrap();
    let mut out = vec![];
    for (i, line) in text.lines().enumerate() {
        if let Some(pos) = line.find("// @c ") {
            let rest = &line[pos + 6..];
            if let Some((name, kind)) = rest.split_once(':') {
                out.push((i as u32 + 1, name.trim().to_string(), kind.trim().to_string()));
            }
        }
    }
    out
}

fn canonical(p: &Path) -> String {
    std::fs::canonicalize(p).unwrap().display().to_string()
}

fn cmd_constructs(test: &Path, interface: &[PathBuf], args: &[String]) -> Result<(), String> {
    let t0 = Instant::now();
    let tu = parse(test, args, true)?;
    let parse_ms = t0.elapsed().as_secs_f64() * 1e3;
    let (errors, warnings, first) = diagnostics(&tu);
    println!("parse: {parse_ms:.1} ms, {errors} errors, {warnings} warnings");
    for e in &first {
        println!("  {e}");
    }
    let interface: Vec<String> = interface.iter().map(|p| canonical(p)).collect();
    // The test file and the author's helpers next to it.
    let dir = test.parent().unwrap();
    let mut files: Vec<String> = std::fs::read_dir(dir)
        .unwrap()
        .filter_map(|e| e.ok())
        .map(|e| canonical(&e.path()))
        .collect();
    files.sort();
    let t1 = Instant::now();
    let (nodes, macros) = walk(&tu, &files);
    let walk_ms = t1.elapsed().as_secs_f64() * 1e3;
    println!("walk: {walk_ms:.1} ms, {} cursors in {} files, {} macro expansions", nodes.len(), files.len(), macros.len());

    let mut markers = vec![];
    for f in &files {
        for (line, name, kind) in construct_markers(Path::new(f)) {
            markers.push((f.clone(), line, name, kind));
        }
    }
    println!("\n== constructs ({}) ==", markers.len());
    let mut missing = 0;
    for (f, line, name, kind) in &markers {
        let hits: Vec<usize> = (0..nodes.len())
            .filter(|&i| {
                let (a, _) = extent(nodes[i].cursor);
                kind_name(nodes[i].kind) == *kind && a.file == *f && a.loc.line == *line
            })
            .collect();
        let status = if hits.is_empty() { "NOT FOUND" } else { "found" };
        if hits.is_empty() {
            missing += 1;
        }
        println!("\n[{status}] {name} ({}:{line}, want {kind})", short(f));
        // Everything that starts on the line, outermost first, for the evidence.
        for i in 0..nodes.len() {
            let (a, _) = extent(nodes[i].cursor);
            if a.file == *f && a.loc.line == *line {
                let pad = "  ".repeat(1 + nodes[i].depth.min(12));
                let mark = if hits.contains(&i) { "*" } else { "-" };
                println!("{pad}{mark} {}", describe(&tu, &nodes, &macros, &interface, i).replace("\n", &format!("\n{pad}")));
            }
        }
    }
    println!("\n== constructs not found: {missing} ==");

    println!("\n== range-for children (implicit begin/end/operator++ calls?) ==");
    for i in 0..nodes.len() {
        if nodes[i].kind == CXCursor_CXXForRangeStmt {
            let (a, _) = extent(nodes[i].cursor);
            let kids: Vec<String> = nodes[i].children.iter().map(|&c| kind_name(nodes[c].kind)).collect();
            let all: usize = subtree(&nodes, i).iter().filter(|&&c| nodes[c].kind == CXCursor_CallExpr).count();
            println!("  line {}: children {:?}; CallExprs in subtree: {all}", a.loc.line, kids);
            for c in subtree(&nodes, i) {
                if nodes[c].kind == CXCursor_CallExpr {
                    println!("    call `{}` line {}", spelling_of(nodes[c].cursor), extent(nodes[c].cursor).0.loc.line);
                }
            }
        }
    }

    println!("\n== lambdas ==");
    for i in 0..nodes.len() {
        if nodes[i].kind == CXCursor_LambdaExpr {
            let (a, _) = extent(nodes[i].cursor);
            let kids: Vec<String> = nodes[i]
                .children
                .iter()
                .map(|&c| format!("{} `{}`", kind_name(nodes[c].kind), spelling_of(nodes[c].cursor)))
                .collect();
            let mut chain = vec![];
            let mut p = nodes[i].parent;
            while let Some(pi) = p {
                chain.push(format!("{} `{}`", kind_name(nodes[pi].kind), spelling_of(nodes[pi].cursor)));
                if nodes[pi].kind == CXCursor_CallExpr {
                    break;
                }
                p = nodes[pi].parent;
            }
            println!("  line {}: children {:?}\n    parents up to the call: {:?}", a.loc.line, kids, chain);
        }
    }

    println!("\n== destructors / implicit calls ==");
    let dtor_calls = nodes.iter().filter(|n| n.kind == CXCursor_CallExpr && spelling_of(n.cursor).starts_with('~')).count();
    println!("  CallExpr cursors named ~X: {dtor_calls} (implicit destructor calls at scope end are not in libclang's AST)");

    println!("\n== unexposed cursors ==");
    let mut by_kind: std::collections::BTreeMap<String, usize> = Default::default();
    for i in 0..nodes.len() {
        let k = nodes[i].kind;
        if k == CXCursor_UnexposedExpr || k == CXCursor_UnexposedStmt || k == CXCursor_UnexposedDecl || k == CXCursor_UnexposedAttr {
            let toks = tokens(&tu, file_range(&tu, nodes[i].cursor));
            let text: Vec<String> = toks.iter().map(|t| t.0.clone()).collect();
            let kids: Vec<String> = nodes[i].children.iter().map(|&c| kind_name(nodes[c].kind)).collect();
            let key = format!("{} children={:?}", kind_name(k), kids);
            *by_kind.entry(key).or_default() += 1;
            let (a, _) = extent(nodes[i].cursor);
            if std::env::var("PROBE_ALL_UNEXPOSED").is_ok() {
                println!("  {}:{} {} `{}` {}", short(&a.file), a.loc.line, kind_name(k), text.join(" "), type_info(nodes[i].cursor));
            }
        }
    }
    for (k, n) in by_kind {
        println!("  {n:4} x {k}");
    }
    let mut kinds: std::collections::BTreeMap<String, usize> = Default::default();
    for n in &nodes {
        *kinds.entry(kind_name(n.kind)).or_default() += 1;
    }
    println!("\n== cursor kinds seen ==");
    for (k, n) in kinds {
        println!("  {n:5} {k}");
    }
    Ok(())
}

fn subtree(nodes: &[Node], id: usize) -> Vec<usize> {
    let mut out = vec![];
    let mut stack = nodes[id].children.clone();
    while let Some(c) = stack.pop() {
        out.push(c);
        stack.extend(nodes[c].children.iter().copied());
    }
    out
}

fn cmd_headers(file: &Path, args: &[String]) -> Result<(), String> {
    let t0 = Instant::now();
    let tu = parse(file, args, false)?;
    let ms = t0.elapsed().as_secs_f64() * 1e3;
    let (errors, warnings, first) = diagnostics(&tu);
    println!("{} {:?}: {ms:.0} ms, {errors} errors, {warnings} warnings", file.display(), args);
    for e in first {
        println!("  {e}");
    }
    if errors > 0 {
        std::process::exit(1);
    }
    Ok(())
}

fn cmd_time(test: &Path, repeat: usize, args: &[String]) -> Result<(), String> {
    let dir = test.parent().unwrap();
    let files: Vec<String> = std::fs::read_dir(dir).unwrap().filter_map(|e| e.ok()).map(|e| canonical(&e.path())).collect();
    let mut parse_ms = vec![];
    let mut walk_ms = vec![];
    for _ in 0..repeat {
        let t0 = Instant::now();
        let tu = parse(test, args, true)?;
        parse_ms.push(t0.elapsed().as_secs_f64() * 1e3);
        let t1 = Instant::now();
        let (nodes, _) = walk(&tu, &files);
        // Touch what the rewriter reads per cursor: kind, extent, referenced decl, type.
        let mut sink = 0usize;
        for n in &nodes {
            let (a, _) = extent(n.cursor);
            sink += a.loc.line as usize + kind_name(n.kind).len() + type_info(n.cursor).len();
            unsafe {
                let r = clang_getCursorReferenced(n.cursor);
                if clang_Cursor_isNull(r) == 0 {
                    sink += spelling(clang_getCursorLocation(clang_getCanonicalCursor(r))).loc.line as usize;
                }
            }
        }
        walk_ms.push(t1.elapsed().as_secs_f64() * 1e3);
        std::hint::black_box(sink);
    }
    let med = |v: &mut Vec<f64>| {
        v.sort_by(|a, b| a.partial_cmp(b).unwrap());
        v[v.len() / 2]
    };
    println!(
        "parse median {:.1} ms (min {:.1}), walk+inspect median {:.1} ms, over {repeat} runs",
        med(&mut parse_ms.clone()),
        parse_ms.iter().cloned().fold(f64::MAX, f64::min),
        med(&mut walk_ms)
    );
    Ok(())
}

fn main() {
    let t0 = Instant::now();
    let (path, version) = match load() {
        Ok(v) => v,
        Err(e) => {
            eprintln!("error: {e}");
            std::process::exit(2);
        }
    };
    let load_ms = t0.elapsed().as_secs_f64() * 1e3;
    let lib = clang_sys::get_library().unwrap();
    println!(
        "libclang: {path}\n  clang_getClangVersion: {version}\n  clang-sys version(): {:?}\n  clang_getCursorBinaryOperatorKind available: {}\n  load: {load_ms:.1} ms",
        lib.version(),
        lib.version().map_or(false, |v| v >= clang_sys::Version::V17_0),
    );
    let argv: Vec<String> = std::env::args().collect();
    let result = match argv.get(1).map(String::as_str) {
        Some("version") => Ok(()),
        Some("constructs") => {
            let interface: Vec<PathBuf> = argv[3].split(',').map(PathBuf::from).collect();
            cmd_constructs(Path::new(&argv[2]), &interface, &argv[4..])
        }
        Some("headers") => cmd_headers(Path::new(&argv[2]), &argv[3..]),
        Some("time") => cmd_time(Path::new(&argv[2]), argv[3].parse().unwrap(), &argv[4..]),
        _ => Err("usage: probe version | constructs <test> <interface,...> [args] | headers <file> [args] | time <test> <n> [args]".into()),
    };
    if let Err(e) = result {
        eprintln!("error: {e}");
        std::process::exit(1);
    }
}
