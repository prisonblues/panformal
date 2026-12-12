use std::collections::{HashMap, HashSet};
// Kosaraju's two iterative passes keep deep override chains off the stack.
pub fn components<'a>(
    statements: impl Iterator<Item = &'a str>,
    edges: &HashMap<&'a str, Vec<&'a str>>,
) -> HashMap<&'a str, usize> {
    let mut seen = HashSet::new();
    let mut order = vec![];
    let mut reverse: HashMap<&str, Vec<&str>> = HashMap::new();
    for s in statements {
        let mut work = vec![(s, false)];
        while let Some((id, finished)) = work.pop() {
            if finished {
                order.push(id);
                continue;
            }
            if seen.insert(id) {
                work.push((id, true));
                for &target in edges.get(id).into_iter().flatten() {
                    reverse.entry(target).or_default().push(id);
                    work.push((target, false));
                }
            }
        }
    }
    let mut groups = HashMap::new();
    for (i, id) in order.into_iter().rev().enumerate() {
        let mut work = vec![id];
        while let Some(node) = work.pop() {
            if seen.remove(node) {
                groups.insert(node, i);
                if let Some(parents) = reverse.get(node) {
                    work.extend(parents);
                }
            }
        }
    }
    groups
}
