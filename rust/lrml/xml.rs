//! A small ordered output tree. Omit skippable edges while rendering compact XML.
const LRML: &str = " xmlns:lrml=\"http://docs.oasis-open.org/legalruleml/ns/v1.0/\"";
const RULEML: &str = " xmlns:ruleml=\"http://ruleml.org/spec\"";
const XS: &str = " xmlns:xs=\"http://www.w3.org/2001/XMLSchema\"";
const XSI: &str = " xmlns:xsi=\"http://www.w3.org/2001/XMLSchema-instance\"";

pub struct Node {
    tag: &'static str,
    attrs: Vec<(&'static str, String)>,
    value: Option<String>,
    pub children: Vec<Node>,
}

pub fn el(tag: &'static str) -> Node {
    Node {
        tag,
        attrs: vec![],
        value: None,
        children: vec![],
    }
}
pub fn wrap(tag: &'static str, child: Node) -> Node {
    el(tag).with(child)
}
pub fn keyed(tag: &'static str, key: impl Into<String>) -> Node {
    el(tag).attr("key", key)
}
pub fn reference(tag: &'static str, key: &str) -> Node {
    el(tag).attr("keyref", format!("#{key}"))
}
pub fn arg(i: usize, child: Node) -> Node {
    el("ruleml:arg").attr("index", i.to_string()).with(child)
}
pub fn ind(iri: &str) -> Node {
    el("ruleml:Ind").attr("iri", iri)
}
pub fn data(kind: &str, s: &str) -> Node {
    el("ruleml:Data").attr("xsi:type", kind).words(s)
}
pub fn slot(k: &str, v: Node) -> Node {
    wrap("ruleml:slot", ind(k)).with(v)
}
pub fn op(iri: &str) -> Node {
    wrap("ruleml:op", el("ruleml:Rel").attr("iri", iri))
}
pub fn judgement(atom: Node) -> Node {
    el("ruleml:Operation")
        .attr("type", super::vocab::JUDGEMENT)
        .with(el("ruleml:formula").attr("index", "1").with(atom))
}
pub fn junction(tag: &'static str, key: &str, nodes: Vec<Node>) -> Node {
    let mut out = el(tag);
    if !key.is_empty() {
        out = out.attr("key", key);
    }
    for (i, node) in nodes.into_iter().enumerate() {
        out.push(
            el("ruleml:formula")
                .attr("index", (i + 1).to_string())
                .with(node),
        );
    }
    out
}

fn escape(out: &mut String, s: &str, attr: bool) {
    for c in s.chars() {
        match c {
            '&' => out.push_str("&amp;"),
            '<' => out.push_str("&lt;"),
            '>' => out.push_str("&gt;"),
            '\r' => out.push_str("&#13;"),
            '\n' if attr => out.push_str("&#10;"),
            '\t' if attr => out.push_str("&#9;"),
            '"' if attr => out.push_str("&quot;"),
            _ => out.push(c),
        }
    }
}
impl Node {
    pub fn attr(mut self, k: &'static str, v: impl Into<String>) -> Self {
        self.attrs.push((k, v.into()));
        self
    }
    pub fn words(mut self, s: &str) -> Self {
        self.value = Some(s.into());
        self
    }
    pub fn with(mut self, n: Node) -> Self {
        self.push(n);
        self
    }
    pub fn push(&mut self, n: Node) {
        self.children.push(n);
    }
    pub fn comment(&mut self, s: &str) {
        if !s.is_empty() {
            self.push(wrap("lrml:hasComment", el("lrml:Comment").words(s)));
        }
    }
    pub fn paraphrase(&mut self, s: &str) {
        if !s.is_empty() {
            self.push(wrap("lrml:hasParaphrase", el("lrml:Paraphrase").words(s)));
        }
    }
    fn uses(&self, ns: &str) -> bool {
        self.tag.starts_with(ns)
            || self.attrs.iter().any(|(k, _)| k.starts_with(ns))
            || self.children.iter().any(|n| n.uses(ns))
    }
    fn skip(&self, parent: &str) -> bool {
        !self.children.is_empty()
            && match self.tag {
                "lrml:hasTemplate" => parent != "lrml:FactualStatement",
                "ruleml:arg" | "ruleml:op" | "ruleml:formula" | "ruleml:declare"
                | "ruleml:strong" => true,
                tag => tag.starts_with("lrml:has"),
            }
    }
    pub fn render(&self, out: &mut String, depth: usize, compact: bool, parent: &str) {
        if compact && self.skip(parent) {
            for child in &self.children {
                child.render(out, depth, compact, self.tag);
            }
            return;
        }
        let pad = "  ".repeat(depth);
        out.push_str(&pad);
        out.push('<');
        out.push_str(self.tag);
        if depth == 0 {
            let root = self.tag == "lrml:LegalRuleML";
            out.push_str(LRML);
            if root || self.uses("ruleml:") {
                out.push_str(RULEML);
            }
            if root {
                out.push_str(XS);
            }
            if root || self.uses("xsi:") {
                out.push_str(XSI);
            }
        }
        for (name, v) in &self.attrs {
            out.push(' ');
            out.push_str(name);
            out.push_str("=\"");
            escape(out, v, true);
            out.push('"');
        }
        if let Some(s) = &self.value {
            out.push('>');
            escape(out, s, false);
        } else if self.children.is_empty() {
            out.push_str("/>\n");
            return;
        } else {
            out.push_str(">\n");
            for child in &self.children {
                child.render(out, depth + 1, compact, self.tag);
            }
            out.push_str(&pad);
        }
        out.push_str("</");
        out.push_str(self.tag);
        out.push_str(">\n");
    }
}
