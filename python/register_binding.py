

from graph_utils import left_edge, num_colors_used


def compute_lifetimes(dfg):

    lifetimes = {}
    primary_outputs = []

    # -- External / primary inputs --
    external_inputs = set()
    for op in dfg.non_nop_operations():
        if op.start_time is None:
            raise ValueError(
                f"Operation '{op.id}' has no start_time -- "
                "run scheduler.schedule_dfg(dfg) before register binding."
            )
        external_inputs.update(op.external_operands())

    for ext in sorted(external_inputs):
        consumers = [op for op in dfg.non_nop_operations() if ext in op.operands]
        earliest_use = min(op.start_time for op in consumers)
        death = max(op.start_time for op in consumers)

        if ext in dfg.input_arrival:
            birth = dfg.input_arrival[ext]
            if birth > earliest_use:
                raise ValueError(
                    f"input_arrival['{ext}'] = {birth} is later than its "
                    f"earliest use at step {earliest_use} -- an input can't "
                    "arrive after the operation that needs it has already started."
                )
        else:
            birth = earliest_use  # just-in-time default

        lifetimes[ext] = (birth, death)

    # -- Operation outputs (internal variables + primary outputs) --
    for op in dfg.non_nop_operations():
        real_successors = [s for s in op.successors if s != dfg.sink_id]
        birth = op.start_time + op.delay

        if real_successors:
            death = max(dfg.operations[succ_id].start_time for succ_id in real_successors)
        else:
            death = birth
            primary_outputs.append(op.id)

        lifetimes[op.id] = (birth, death)

    return lifetimes, primary_outputs


def bind_registers(dfg):

    lifetimes, primary_outputs = compute_lifetimes(dfg)
                    #lifetimes = {'a_in': (1, 2), 'b_in': (1, 2), 'c_in': (1, 1), 'd_in': (1, 1), 'dx_in': (1, 1), 'dy_in': (1, 1), 'e_in': (2, 2), 
                    # 'f_in': (3, 3), 'g_in': (2, 2), 'k_in': (1, 1), 'u_in': (1, 1), 'x_in': (1, 1), 'y_in': (1, 1), 'v1': (2, 2), 'v2': (2, 2), 
                    # 'v3': (2, 2), 'v4': (3, 3), 'v5': (2, 2), 'v6': (3, 3), 'v7': (3, 3), 'v8': (4, 4), 'v9': (3, 3), 'v10': (4, 4), 'v11': (5, 5)}
                    #primary_outputs=  ['v9', 'v11']
    reg_of = left_edge(lifetimes)
    binding = {name: f"R{idx + 1}" for name, idx in reg_of.items()}
    num_registers = num_colors_used(reg_of)

    return binding, num_registers, primary_outputs
