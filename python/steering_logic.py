from register_binding import compute_lifetimes


# every operand (including external inputs) is read from its register
def _source_name(dfg, reg_binding, operand):
    return reg_binding[operand]


# (fu, slot) -> {step: register feeding that slot}
def compute_fu_input_sources(dfg, fu_binding, reg_binding):
    instance_ops = {}
    for op in dfg.non_nop_operations():
        instance = fu_binding[op.id]
        instance_ops.setdefault(instance, []).append(op)

    sources = {}
    for instance, ops in instance_ops.items():
        max_arity = max(len(op.operands) for op in ops)

        for slot in range(max_arity):
            select_by_step = {}
            for op in ops:
                if slot < len(op.operands):
                    select_by_step[op.start_time] = _source_name(dfg, reg_binding, op.operands[slot])
            sources[(instance, slot)] = select_by_step

    return sources


# register -> {step: what writes it (an FU or an input pin)}
def compute_register_writers(dfg, fu_binding, reg_binding):
    lifetimes, _ = compute_lifetimes(dfg)
    register_writers = {}

    for name, reg in reg_binding.items():
        if name in dfg.operations and not dfg.operations[name].is_nop():
            op = dfg.operations[name]
            write_step = op.start_time + op.delay
            source_label = fu_binding[name]
        else:
            # external input: loaded at its birth (arrival or first use)
            write_step = lifetimes[name][0]
            source_label = name

        writers = register_writers.setdefault(reg, {})
        if write_step in writers:
            raise ValueError(
                f"Register {reg} written by both '{writers[write_step]}' and "
                f"'{source_label}' at step {write_step} -- lifetimes overlap."
            )
        writers[write_step] = source_label

    return register_writers


def build_fu_input_muxes(dfg, fu_binding, reg_binding):
    all_sources = compute_fu_input_sources(dfg, fu_binding, reg_binding)

    # mux only if the slot sees more than one source
    muxes = {}
    for (instance, slot), select_by_step in all_sources.items():
        distinct_sources = set(select_by_step.values())
        if len(distinct_sources) > 1:
            muxes[(instance, slot)] = {
                "type": "fu_input",
                "target": instance,
                "operand_slot": slot,
                "select_by_step": select_by_step,
                "sources": sorted(distinct_sources),
            }

    return muxes


def build_register_input_muxes(dfg, fu_binding, reg_binding):
    all_writers = compute_register_writers(dfg, fu_binding, reg_binding)

    muxes = {}
    for reg, select_by_step in all_writers.items():
        distinct_sources = set(select_by_step.values())
        if len(distinct_sources) > 1:
            muxes[reg] = {
                "type": "register_input",
                "target": reg,
                "select_by_step": select_by_step,
                "sources": sorted(distinct_sources),
            }

    return muxes


def generate_steering_logic(dfg, fu_binding, reg_binding):
    return {
        "fu_input_muxes": build_fu_input_muxes(dfg, fu_binding, reg_binding),
        "register_input_muxes": build_register_input_muxes(dfg, fu_binding, reg_binding),
    }
