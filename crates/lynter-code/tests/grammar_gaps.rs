//! Valid TypeScript and JavaScript that the released grammars cannot read.
//! Each case was a false `syntax-error` finding.
#![cfg(all(feature = "lang-typescript", feature = "lang-javascript"))]

mod common;
use common::{messages, run};

const SYNTAX: &str = "version: 1\ndefaults:\n  rules:\n    syntax-error: {enabled: true}\n";

fn findings(path: &str, src: &str) -> Vec<String> {
    messages(&run(SYNTAX, path, src).unwrap_or_else(|| panic!("{path}: no result")))
}

#[test]
fn valid_code_has_no_syntax_error() {
    for (path, src) in [
        ("a.d.mts", "export type * from './model.d.mts'\n"),
        ("b.ts", "export type * as model from \"./model\";\n"),
        (
            "c.mjs",
            "await using(site.root, {}, async (get) => { await get('/') })\n",
        ),
        ("d.ts", "async function f() { await using (a, b); }\n"),
    ] {
        assert!(
            findings(path, src).is_empty(),
            "{path}: {:?}",
            findings(path, src)
        );
    }
}

#[test]
fn a_real_error_beside_a_gap_is_still_reported_at_its_place() {
    let src = "export type * from './é'\nawait using(a)\nconst = ;\n";
    let got = findings("a.ts", src);
    assert_eq!(got.len(), 1, "{got:?}");
    assert!(got[0].starts_with("syntax-error:3:"), "{got:?}");
}

#[test]
fn broken_code_that_only_looks_like_a_gap_is_still_reported() {
    for src in [
        "export type = 1;\n",
        "exports type * 2;\n",
        "await using = ;\n",
    ] {
        assert!(!findings("a.ts", src).is_empty(), "{src}");
    }
}

#[test]
fn other_rules_read_the_original_text() {
    let c = "version: 1\ndefaults:\n  rules:\n    identifier-case: {enabled: true}\n";
    let src = "export type * from './m'\nconst bad_name = await using(a)\n";
    let r = run(c, "a.ts", src).unwrap();
    assert_eq!(r.violations.len(), 1);
    assert_eq!(&src[r.violations[0].start..r.violations[0].end], "bad_name");
    assert_eq!(r.text, src);
}
