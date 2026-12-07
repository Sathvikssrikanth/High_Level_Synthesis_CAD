

from graph_utils import build_conflict_graph, greedy_color, num_colors_used


def bind_functional_units(dfg):
    """
    dfg: a DFG that has already been scheduled (start_time set on every
         operation).

    Returns:
      binding: dict {op_id: instance_name}, e.g. {"v1": "mult_1", ...}
      instance_counts: dict {resource_type: number_of_instances_used}
    """
    by_type = dfg.operations_by_resource_class()  #by_type = {'mult': [v1,v2,v3,v4,v6,v7], 'alu': [v5,v8,v9,v10,v11]} (NOPs excluded).
    binding = {}
    instance_counts = {}

    for res_type, ops in by_type.items():
        for op in ops:
            if op.start_time is None:
                raise ValueError(
                    f"Operation '{op.id}' has no start_time -- "
                    "run scheduler.schedule_dfg(dfg) before FU binding."
                )

        intervals = {op.id: (op.start_time, op.start_time + op.delay - 1) for op in ops}
                    #intervals= {'v1': (1, 1), 'v2': (1, 1), 'v3': (1, 1), 'v4': (2, 2), 'v6': (2, 2), 'v7': (2, 2)}   Iter1
                       # intervals = {'v5': (1, 1), 'v8': (3, 3), 'v9': (2, 2), 'v10': (3, 3), 'v11': (4, 4)}       Iter2
        
        conflict_graph = build_conflict_graph(intervals)  
                                        # conflict_graph=   {'v1': {'v2', 'v3'}, 'v2': {'v3', 'v1'}, 'v3': {'v2', 'v1'}, 'v4': {'v7', 'v6'}, 'v6': {'v7', 'v4'}, 'v7': {'v4', 'v6'}}    Iter1
                                        # conflict_graph=   {'v5': set(), 'v8': {'v10'}, 'v9': set(), 'v10': {'v8'}, 'v11': set()}          Iter2
        
        colors = greedy_color(conflict_graph)
                                         # colors = {'v1': 0, 'v2': 1, 'v3': 2, 'v4': 0, 'v6': 1, 'v7': 2}
                                         #           {'v8': 0, 'v10': 1, 'v5': 0, 'v9': 0, 'v11': 0}

        count = num_colors_used(colors)         #Given a {id: color_index} mapping, returns the count of distinct colors.
        instance_counts[res_type] = count

        for op_id, color in colors.items():
            # 1-indexed instance names: mult_1, mult_2, ...
            binding[op_id] = f"{res_type}_{color + 1}"

    return binding, instance_counts


def validate_against_schedule(instance_counts, expected_resource_count):  #Compares the instance counts found by coloring against the
                                                                        #resource_count dict returned by scheduler
    mismatches = {}
    for res_type, expected in expected_resource_count.items():
        actual = instance_counts.get(res_type, 0)
        if actual != expected:
            mismatches[res_type] = (expected, actual)
    return mismatches
