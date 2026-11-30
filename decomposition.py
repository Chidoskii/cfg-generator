from copy import copy


def decomposition_expression(graph):
    """Reduce a validated CFG by sequencing and nesting course primes."""
    graph = copy(graph)
    graph.nodes = graph.nodes.copy()
    graph.node_types = graph.node_types.copy()
    graph.remove_empty_entries()

    terms = {
        node: ("P1",)
        for node, kind in graph.node_types.items()
        if kind not in {"decision", "entry", "exit"}
    }
    exit_node = next(node for node, text in graph.nodes.items() if text == "EXIT")
    entry = graph.entry_node
    incoming = {node: [] for node in graph.nodes}
    outgoing = {node: [] for node in graph.nodes}
    for source, target, label in graph.edges:
        outgoing[source].append((target, label))
        incoming[target].append(source)

    def replace(start, removed, end, expression):
        """Contract a region with a single entry and a single exit edge."""
        for node in (start, *removed):
            for target, _ in outgoing[node]:
                incoming[target].remove(node)
        for node in removed:
            del outgoing[node], incoming[node]
            terms.pop(node, None)
        terms[start] = expression
        outgoing[start] = [(end, "")]
        incoming[end].append(start)

    def nested(prime, *bodies):
        if not any(bodies):
            return (prime,)
        return (f"{prime}({', '.join(' ; '.join(body) for body in bodies)})",)

    def arm(target, decision):
        if (
            target in terms
            and target != entry
            and incoming[target] == [decision]
            and len(outgoing[target]) == 1
        ):
            return outgoing[target][0][0], target
        return target, None

    def describe(start, end, region):
        descriptions = []
        for node in sorted(region):
            expression = " ; ".join(terms.get(node, ())) or graph.node_types[node]
            destinations = ", ".join(
                f"{label}->{target}" if label else str(target)
                for target, label in outgoing[node]
            )
            descriptions.append(f"{node} ({expression}): [{destinations}]")
        return f"G(entry={start}, exit={end}; " + "; ".join(descriptions) + ")"

    def reachable(start, adjacency, stop):
        seen = set()
        pending = [start]
        while pending:
            node = pending.pop()
            if node != stop and node not in seen:
                seen.add(node)
                pending.extend(adjacency[node])
        return seen

    def residual_region():
        # Find the smallest closed region with a single entry and continuation.
        # Reducing it can expose a structured branch or loop around it.
        targets = {
            node: [target for target, _ in successors]
            for node, successors in outgoing.items()
        }
        reaches_end = {node: reachable(node, incoming, None) for node in outgoing}
        best = None
        for start, successors in outgoing.items():
            if start in terms or len(successors) < 2:
                continue
            for end in outgoing:
                if end == start:
                    continue
                region = reachable(start, targets, end)
                interior = region - {start}
                if exit_node in region or entry in interior or any(
                    parent not in region for node in interior for parent in incoming[node]
                ):
                    continue
                if not region <= reaches_end[end]:
                    continue
                if best is None or len(region) < len(best[2]):
                    best = start, end, region
        return best

    while True:
        for start, successors in outgoing.items():
            if start in terms and len(successors) == 1:
                target, label = successors[0]
                if (
                    not label
                    and target in terms
                    and target not in {start, entry}
                    and incoming[target] == [start]
                    and len(outgoing[target]) == 1
                    and outgoing[target][0][0] != target
                ):
                    end = outgoing[target][0][0]
                    replace(start, (target,), end, terms[start] + terms[target])
                    break

            if len(successors) != 2 or {label for _, label in successors} != {"True", "False"}:
                continue

            branches = {label: target for target, label in successors}
            yes, no = branches["True"], branches["False"]

            # A true edge back to a straight-line body is a post-test loop.
            if (
                yes in terms
                and no not in {yes, start}
                and outgoing[yes] == [(start, "")]
                and incoming[start] == [yes]
                and start != entry
            ):
                # This reduction keeps the body entry visible to its predecessors.
                replace(yes, (start,), no, nested("D3", terms[yes]))
                break

            yes_end, yes_body = arm(yes, start)
            no_end, no_body = arm(no, start)

            # A true arm returning to the condition is a pre-test loop.
            if yes_end == start and no not in {start, yes}:
                body = terms[yes_body] if yes_body is not None else ()
                removed = (yes_body,) if yes_body is not None else ()
                replace(start, removed, no, nested("D2", body))
                break

            if yes == no and yes != start:
                replace(start, (), yes, ("D0",))
                break

            if yes_end == no and yes_body is not None and no != start:
                replace(start, (yes_body,), no, nested("D0", terms[yes_body]))
                break
            if no_end == yes and no_body is not None and yes != start:
                replace(start, (no_body,), yes, nested("D0", terms[no_body]))
                break
            if (
                yes_body is not None and no_body is not None
                and yes_end == no_end and yes_end not in {start, yes, no}
            ):
                replace(
                    start, (yes_body, no_body), yes_end,
                    nested("D1", terms[yes_body], terms[no_body]),
                )
                break
        else:
            residual = residual_region()
            if residual is None:
                break
            start, end, region = residual
            expression = describe(start, end, region)
            replace(start, sorted(region - {start}), end, (expression,))

    if entry == exit_node and len(outgoing) == 1:
        return "EMPTY"
    if len(outgoing) == 2 and entry in terms and outgoing[entry] == [(exit_node, "")]:
        return " ; ".join(terms[entry])

    return describe(entry, exit_node, outgoing)
