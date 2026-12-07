from steering_logic import (
    compute_fu_input_sources,
    compute_register_writers,
    build_fu_input_muxes,
    build_register_input_muxes,
)
from dfg import display_label
from register_binding import compute_lifetimes
import re


def generate_report(dfg, sched_result, fu_binding, instance_counts,
                     reg_binding, num_registers, primary_outputs, steering):
    lines = []
    lines.append("=" * 60)
    lines.append("HLS DATAPATH REPORT")
    lines.append("=" * 60)

    lines.append("")
    lines.append(f"Latency (lambda): {sched_result['lambda']} cycles")

    lines.append("")
    lines.append("--- Schedule ---")
    for op in sorted(dfg.non_nop_operations(), key=lambda o: (o.start_time, _nat(o.id))):
        finish = op.start_time + op.delay - 1
        lines.append(f"  step {op.start_time:>2} - {finish:<2} : {op.id:<6} ({display_label(op)})")

    lines.append("")
    lines.append("--- Resource usage (discovered by scheduling) ---")
    for res_type, count in sorted(sched_result["resource_count"].items()):
        lines.append(f"  {res_type:<10}: {count} instance(s)")

    lines.append("")
    lines.append("--- FU binding ---")
    for op_id, instance in sorted(fu_binding.items(), key=lambda kv: _nat(kv[0])):
        op = dfg.operations[op_id]
        lines.append(f"  {op_id:<6} ({display_label(op)}) -> {instance}")

    lines.append("")
    lines.append("--- Register binding ---")
    lines.append(f"  Total registers used: {num_registers}")
    # inputs first, then v1, v2, ...
    for var_id, reg in sorted(reg_binding.items(),
                              key=lambda kv: (kv[0] in dfg.operations, _nat(kv[0]))):
        tag = " (primary output)" if var_id in primary_outputs else ""
        lines.append(f"  {var_id:<6} -> {reg}{tag}")

    fu_muxes = steering["fu_input_muxes"]
    reg_muxes = steering["register_input_muxes"]

    lines.append("")
    lines.append(f"--- Steering logic: FU input muxes ({len(fu_muxes)}) ---")
    if not fu_muxes:
        lines.append("  (none needed)")
    for (instance, slot), spec in sorted(fu_muxes.items(), key=lambda kv: (_nat(kv[0][0]), kv[0][1])):
        lines.append(f"  MUX at {instance}, operand slot {slot}:")
        for step, source in sorted(spec["select_by_step"].items()):
            lines.append(f"      step {step}: select {source}")

    lines.append("")
    lines.append(f"--- Steering logic: register input muxes ({len(reg_muxes)}) ---")
    if not reg_muxes:
        lines.append("  (none needed)")
    for reg, spec in sorted(reg_muxes.items(), key=lambda kv: _nat(kv[0])):
        lines.append(f"  MUX at {reg}:")
        for step, source in sorted(spec["select_by_step"].items()):
            lines.append(f"      step {step}: select {source}")

    lines.append("")
    lines.append("=" * 60)
    return "\n".join(lines)


def _dot_id(name):
    return "n_" + "".join(c if c.isalnum() else "_" for c in name)


def generate_dot(dfg, fu_binding, instance_counts, reg_binding,
                  primary_outputs, steering):
    fu_sources = compute_fu_input_sources(dfg, fu_binding, reg_binding)
    fu_muxes = build_fu_input_muxes(dfg, fu_binding, reg_binding)

    reg_writers = compute_register_writers(dfg, fu_binding, reg_binding)
    reg_muxes = build_register_input_muxes(dfg, fu_binding, reg_binding)

    lines = []
    lines.append("digraph Datapath {")
    lines.append('  rankdir=TB;')
    lines.append('  node [fontname="Helvetica"];')

    declared = set()

    def declare(node_id, label, shape, extra=""):
        if node_id not in declared:
            lines.append(f'  {node_id} [label="{label}", shape={shape}{extra}];')
            declared.add(node_id)

    # FUs and registers as boxes
    for instance in sorted(instance_counts_to_instances(instance_counts, fu_binding), key=_nat):
        declare(_dot_id(instance), instance, "box", ', style=filled, fillcolor="#cfe8ff"')

    for reg in sorted(set(reg_binding.values()), key=_nat):
        declare(_dot_id(reg), reg, "box", ', style="rounded,filled", fillcolor="#d9f2d9"')

    # FU inputs: direct wire, or a mux if the source changes
    for (instance, slot), select_by_step in sorted(fu_sources.items(), key=lambda kv: (_nat(kv[0][0]), kv[0][1])):
        distinct_sources = sorted(set(select_by_step.values()), key=_nat)
        instance_node = _dot_id(instance)

        if len(distinct_sources) > 1:
            mux_id = f"mux_fu_{_dot_id(instance)}_{slot}"
            declare(mux_id, f"MUX\\n{instance} op{slot}", "trapezium",
                    ', style=filled, fillcolor="#ffe6b3"')
            for src in distinct_sources:
                lines.append(f'  {_dot_id(src)} -> {mux_id};')
            lines.append(f'  {mux_id} -> {instance_node} [label="op{slot}"];')
        else:
            src = distinct_sources[0]
            lines.append(f'  {_dot_id(src)} -> {instance_node} [label="op{slot}"];')

    fu_instances = instance_counts_to_instances(instance_counts, fu_binding)

    # register inputs: from an FU or an input pin
    for reg, select_by_step in sorted(reg_writers.items(), key=lambda kv: _nat(kv[0])):
        distinct_sources = sorted(set(select_by_step.values()), key=_nat)
        reg_node = _dot_id(reg)

        if len(distinct_sources) > 1:
            mux_id = f"mux_reg_{_dot_id(reg)}"
            declare(mux_id, f"MUX\\n{reg}", "trapezium", ', style=filled, fillcolor="#ffe6b3"')
            for src in distinct_sources:
                if src not in fu_instances:
                    declare(_dot_id(src), src, "plaintext")
                lines.append(f'  {_dot_id(src)} -> {mux_id};')
            lines.append(f'  {mux_id} -> {reg_node};')
        else:
            src = distinct_sources[0]
            if src not in fu_instances:
                declare(_dot_id(src), src, "plaintext")
            lines.append(f'  {_dot_id(src)} -> {reg_node};')

    for op_id in primary_outputs:
        reg = reg_binding[op_id]
        out_id = f"out_{_dot_id(op_id)}"
        declare(out_id, f"{op_id} (output)", "doublecircle", ', style=filled, fillcolor="#ffd6d6"')
        lines.append(f'  {_dot_id(reg)} -> {out_id};')

    lines.append("}")
    return "\n".join(lines)


def instance_counts_to_instances(instance_counts, fu_binding):
    return set(fu_binding.values())


_OP_SYMBOLS = {"mult": "*", "add": "+", "sub": "-"}


# so that R2 comes before R10
def _nat(name):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", name)]


def _op_expr(op):
    sym = _OP_SYMBOLS.get(op.type)
    if sym and len(op.operands) == 2:
        return f"{op.id} = {op.operands[0]} {sym} {op.operands[1]}"
    return f"{op.id} = {op.type}({', '.join(op.operands)})"


def generate_netlist_text(dfg, fu_binding, instance_counts, reg_binding,
                           primary_outputs, steering):
    fu_sources = compute_fu_input_sources(dfg, fu_binding, reg_binding)
    reg_writers = compute_register_writers(dfg, fu_binding, reg_binding)
    lifetimes, _ = compute_lifetimes(dfg)
    instances = sorted(set(fu_binding.values()), key=_nat)
    ops = dfg.non_nop_operations()
    op_at = {(fu_binding[o.id], o.start_time): o for o in ops}

    def fu_inputs(instance, slot):
        return sorted(set(fu_sources[(instance, slot)].values()), key=_nat)

    def reg_inputs(reg):
        return sorted(set(reg_writers[reg].values()), key=_nat)

    def src_text(src):
        return src if src in instances else f"pin {src}"

    var_at = {(reg_binding[v], lifetimes[v][0]): v for v in reg_binding}
    last_step = max(max(b for b, _ in lifetimes.values()),
                    max(o.start_time + o.delay - 1 for o in ops))

    # which FU slots read each register, and when
    readers = {}
    for (inst, slot), sel in fu_sources.items():
        for step, reg in sel.items():
            readers.setdefault(reg, []).append((step, f"{inst}.op{slot}"))

    L = []
    bar = "=" * 70
    L += [bar, "DATAPATH NETLIST (text form)", bar, ""]

    fu_mux_ct = sum(1 for (i, s) in fu_sources if len(fu_inputs(i, s)) > 1)
    reg_mux_ct = sum(1 for r in reg_writers if len(reg_inputs(r)) > 1)
    L.append("1. SUMMARY")
    L.append(f"   Steps           : 1..{dfg.latency()} (operations); results final at step {last_step}")
    L.append(f"   Functional units: {', '.join(instances)}")
    L.append(f"   Registers       : {len(reg_writers)}")
    L.append(f"   Muxes           : {fu_mux_ct} at FU inputs, {reg_mux_ct} at register inputs")
    L.append("   Notation        : Rk (var) = register Rk currently holding variable 'var'")
    L.append("                     [sel i/n] = select input i (0-based) of an n-input mux")
    L.append("                     pin x = external input x")
    L.append("")

    L.append("2. CYCLE-BY-CYCLE OPERATION")
    for step in range(1, last_step + 1):
        L.append("")
        L.append(f"   --- STEP {step}" + ("  (after last operation: final results latched)" if step > dfg.latency() else "") + " ---")
        loads = sorted(((reg_binding[v], v) for v in reg_binding if lifetimes[v][0] == step),
                       key=lambda rv: _nat(rv[0]))
        L.append("   Register loads (at start of this step):")
        if not loads:
            L.append("      (none)")
        for reg, var in loads:
            src = reg_writers[reg][step]
            ins = reg_inputs(reg)
            tag = f"  [sel {ins.index(src)}/{len(ins)}]" if len(ins) > 1 else ""
            what = f"result of {var}" if src in instances else f"input {var}"
            L.append(f"      {reg} <- {src_text(src)}  ({what}){tag}")
        L.append("   Operations starting:")
        starting = sorted((o for o in ops if o.start_time == step), key=lambda o: _nat(fu_binding[o.id]))
        if not starting:
            L.append("      (none)")
        for o in starting:
            inst = fu_binding[o.id]
            parts = []
            for slot, operand in enumerate(o.operands):
                reg = fu_sources[(inst, slot)][step]
                ins = fu_inputs(inst, slot)
                tag = f" [sel {ins.index(reg)}/{len(ins)}]" if len(ins) > 1 else ""
                parts.append(f"op{slot} <- {reg} ({operand}){tag}")
            busy = f"  busy until step {step + o.delay - 1}" if o.delay > 1 else ""
            L.append(f"      {inst:<8}: {_op_expr(o)}   [{'; '.join(parts)}]{busy}")

    L += ["", "3. FUNCTIONAL UNITS"]
    for inst in instances:
        mine = sorted((o for o in ops if fu_binding[o.id] == inst), key=lambda o: o.start_time)
        L.append("")
        L.append(f"   {inst}  executes: " + ", ".join(f"{o.id}@step{o.start_time}" for o in mine))
        for slot in sorted(s for (i, s) in fu_sources if i == inst):
            ins = fu_inputs(inst, slot)
            if len(ins) == 1:
                L.append(f"      op{slot} <- {ins[0]}   (direct wire, no mux)")
                continue
            L.append(f"      op{slot} <- {len(ins)}:1 MUX   inputs: " +
                     ", ".join(f"{i}={r}" for i, r in enumerate(ins)))
            for step, reg in sorted(fu_sources[(inst, slot)].items()):
                o = op_at[(inst, step)]
                L.append(f"            step {step}: sel {ins.index(reg)} -> {reg} ({o.operands[slot]}) for {o.id}")

    L += ["", "4. REGISTERS"]
    for reg in sorted(reg_writers, key=_nat):
        ins = reg_inputs(reg)
        L.append("")
        L.append(f"   {reg}")
        L.append("      Contents over time:")
        for step in sorted(reg_writers[reg]):
            var = var_at[(reg, step)]
            b, dth = lifetimes[var]
            out = "  [PRIMARY OUTPUT]" if var in primary_outputs else ""
            L.append(f"         {var:<6} steps {b}-{dth}, loaded at step {b} from {src_text(reg_writers[reg][step])}{out}")
        if len(ins) == 1:
            L.append(f"      Input  <- {src_text(ins[0])}   (direct wire, no mux)")
        else:
            L.append(f"      Input  <- {len(ins)}:1 MUX   inputs: " +
                     ", ".join(f"{i}={src_text(r)}" for i, r in enumerate(ins)))
            for step, src in sorted(reg_writers[reg].items()):
                L.append(f"            step {step}: sel {ins.index(src)} -> {src_text(src)}  ({var_at[(reg, step)]})")
        rd = sorted(readers.get(reg, []))
        L.append("      Read by: " + (", ".join(f"{u}@step{s}" for s, u in rd) if rd else "(no FU; output only)"))

    L += ["", "5. PRIMARY OUTPUTS"]
    for op_id in primary_outputs:
        L.append(f"   {op_id} -> read from {reg_binding[op_id]} at step {lifetimes[op_id][0]}")

    L += ["", bar]
    return "\n".join(L)


def generate_compact_netlist(dfg, fu_binding, instance_counts, reg_binding,
                              primary_outputs, steering):
    fu_sources = compute_fu_input_sources(dfg, fu_binding, reg_binding)
    reg_writers = compute_register_writers(dfg, fu_binding, reg_binding)
    instances = sorted(set(fu_binding.values()), key=_nat)

    def drive(sources):
        ins = sorted(set(sources), key=_nat)
        return ins[0] if len(ins) == 1 else f"MUX{len(ins)}({','.join(ins)})"

    L = ["# DATAPATH NETLIST   MUXn(a,b,..) = n-input mux, inputs listed in select order (sel0, sel1, ..)",
         "# X<-Y : net from Y drives input X.  opK = operand input K of a functional unit.  Input names = external pins."]
    for inst in instances:
        kind = "MULT" if inst.startswith("mult") else "ALU "
        slots = sorted(s for (i, s) in fu_sources if i == inst)
        conns = "  ".join(f"op{s}<-{drive(fu_sources[(inst, s)].values())}" for s in slots)
        L.append(f"{kind} {inst:<7}: {conns}")

    direct = []
    for reg in sorted(reg_writers, key=_nat):
        d_src = drive(reg_writers[reg].values())
        if d_src.startswith("MUX"):
            L.append(f"REG  {reg:<7}: D<-{d_src}")
        else:
            direct.append(f"{reg}<-{d_src}")
    if direct:
        L.append("REG  (no mux): D<- " + "  ".join(f"{x.split('<-')[0]}:{x.split('<-')[1]}" for x in direct))

    L.append("OUT  " + "  ".join(f"{v}=Q({reg_binding[v]})" for v in primary_outputs))
    return "\n".join(L)


def build_datapath(dfg, sched_result, fu_binding, instance_counts,
                    reg_binding, num_registers, primary_outputs, steering):
    report = generate_report(
        dfg, sched_result, fu_binding, instance_counts,
        reg_binding, num_registers, primary_outputs, steering,
    )
    dot = generate_dot(
        dfg, fu_binding, instance_counts,
        reg_binding, primary_outputs, steering,
    )
    netlist_text = generate_netlist_text(
        dfg, fu_binding, instance_counts,
        reg_binding, primary_outputs, steering,
    )
    compact = generate_compact_netlist(
        dfg, fu_binding, instance_counts,
        reg_binding, primary_outputs, steering,
    )
    return {"report": report, "dot": dot, "netlist_text": netlist_text,
            "compact_netlist": compact}