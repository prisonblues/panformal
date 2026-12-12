use super::vocab;
use regex::Regex;
use std::{fmt::Write, sync::LazyLock};

fn encode(out: &mut String, s: &str) {
    for b in s.bytes() {
        if b.is_ascii_alphanumeric() || b"-._~".contains(&b) {
            out.push(b as char);
        } else {
            write!(out, "%{b:02X}").unwrap();
        }
    }
}
fn provision(source: &str, id: &str) -> String {
    static EU: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(r"^(http://data\.europa\.eu/eli/[a-z_]+/\d{4}/\d+)/oj$").unwrap()
    });
    static ART: LazyLock<Regex> =
        LazyLock::new(|| Regex::new(r"^Article (\d+)(?:\((\d+)\))?$").unwrap());
    static UK: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(r"^http://www\.legislation\.gov\.uk/id/[a-z]+/\d{4}/\d+$").unwrap()
    });
    static SEC: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(r"^(section|regulation|article) (\d+[A-Z]*)((?:\([0-9A-Za-z]+\))*)$").unwrap()
    });
    if let Some(act) = EU.captures(source)
        && let Some(a) = ART.captures(id)
    {
        let par = a
            .get(2)
            .map_or(String::new(), |p| format!("/par_{}", p.as_str()));
        return format!("{}/art_{}{par}/oj", &act[1], &a[1]);
    }
    if UK.is_match(source)
        && let Some(a) = SEC.captures(id)
    {
        let parts = a[3].replace('(', "/").replace(')', "");
        return format!("{source}/{}/{}{parts}", &a[1], &a[2]);
    }
    source.to_string()
}
pub fn selector(source: &str, id: &str, quote: &str, prefix: &str) -> String {
    let mut iri = provision(source, id);
    write!(iri, "#selector(type={},exact=", vocab::TEXT_QUOTE_SELECTOR).unwrap();
    encode(&mut iri, quote);
    if !prefix.is_empty() {
        iri.push_str(",prefix=");
        encode(&mut iri, prefix);
    }
    iri.push(')');
    iri
}
