


def _predecessors_finished_by(dfg, op, step):
    for pred_id in op.predecessors:
        pred = dfg.operations[pred_id]
        if pred.start_time is None or pred.start_time + pred.delay > step:
            return False
    return True


def _asap_pass(dfg):
    order = dfg.topological_order()                           #Returns operation ids in a valid topological order."
    for op_id in order:
        op = dfg.operations[op_id]                      
        if op_id == dfg.source_id:                          # give node v0 as start time = 1 . 
            op.start_time = 1
            continue
        op.start_time = max(    
            dfg.operations[pred_id].start_time + dfg.operations[pred_id].delay    #compute, "start_time of predecessor" + "delay for each predecessor", then take the max
            for pred_id in op.predecessors
        )


def _compute_alap(dfg, lambda_bound):

    order = dfg.topological_order()             #Output: ['v0','v1','v2','v3','v4','v_sink'].
    t_l = {dfg.sink_id: 1 + lambda_bound}       #Starts the dict with the sink fixed at 1 + 5 = 6

    for op_id in reversed(order):               
        if op_id == dfg.sink_id:                #The sink is already set, and it has no successors
            continue
        op = dfg.operations[op_id]
        t_l[op_id] = min(t_l[succ_id] - op.delay for succ_id in op.successors)   #For each successor: t_l[succ] - op.delay is the latest this op can start so that it finishes before that successor must start.

    return t_l


def _occupied_count(ops_of_type, step):
    return sum(
        1 for op in ops_of_type
        if op.start_time is not None and op.start_time <= step < op.start_time + op.delay
    )


def schedule_dfg(dfg):

    # Step 1: ASAP -> latency bound.
    _asap_pass(dfg)
    lambda_bound = dfg.latency()                #latency() computes sink.start_time - source.start_time.
    for op in dfg.operations.values():
        op.start_time = None                    #every start_time reset to None. the ASAP schedule was only a measuring tool. It lets v1 and v2 run together, which needs 2 multipliers. 
                                                #The real schedule must be built later by List_R under resource sharing

    # Step 2: ALAP against that bound -> slack.
    t_l = _compute_alap(dfg, lambda_bound)      #For each op it computes the latest step it can start without making the total latency exceed λ. 
                                                #Result: t_l[op_id], the latest start time. t_l = {'v1=1, v2=1, v3=1, v4=2, v5=3, v6=2, v7=2, v8=3, v9=4, v10=3, v11=4}


    # Step 3: List_R.
    source = dfg.operations[dfg.source_id]      #dfg.source_id = 'v0'.
    source.start_time = 1                       #v0.start_time = 1

    by_type = dfg.operations_by_resource_class()        #by_type={'mult': [v1,v2,v3,v4,v6,v7], 'alu': [v5,v8,v9,v10,v11]}
    resource_count = {res_type: 1 for res_type in by_type}   #Output: {'mult': 1, 'alu': 1}.
    remaining = {op.id for op in dfg.non_nop_operations()}    #{'v2', 'v5', 'v11', 'v1', 'v10', 'v8', 'v3', 'v9', 'v7', 'v4', 'v6'}


    step = 1
    max_steps_guard = 10 * (len(remaining) + 1)

    while remaining:                # safety limit that stops the while remaining: because remaining shrinks only when an op gets scheduled. If some op never becomes schedulable then issue 
        if step > max_steps_guard:
            raise RuntimeError("List_R exceeded expected step bound -- possible bug.")

        for res_type, ops_of_type in by_type.items(): #res_type = mult ; ops_of_type= [Operation(v1, type=mult, delay=1, start=?), Operation(v2, type=mult, delay=1, start=?), Operation(v3, type=mult, delay=1, start=?), 
                                                        #                 Operation(v4, type=mult, delay=1, start=?), Operation(v6, type=mult, delay=1, start=?), Operation(v7, type=mult, delay=1, start=?)]

            candidates = [                                                          # candidate = list of the res_type type operations that are unscheduled and ready for exrction 
                                                                                    #             basically, selecting which of the ops_of_type are unscheduled 
                op for op in ops_of_type
                if op.id in remaining and _predecessors_finished_by(dfg, op, step)      #Ops that are unscheduled and have all inputs ready. An input is ready if each predecessor has a start_time and start + delay <= step
            ]
            
            zero_slack = [op for op in candidates if t_l[op.id] - step <= 0]        # zero slack happens when current time = latest start time of the operation
            positive_slack = [op for op in candidates if t_l[op.id] - step > 0]     # positive slack means operation ready to start , bt can be started later also , not compulsory now

            # Zero-slack operations are mandatory -- schedule unconditionally.
            for op in sorted(zero_slack, key=lambda o: o.id):                   #start the zero slack instructions in the current steo and remove from "remaining" operation list.
                op.start_time = step
                remaining.discard(op.id)

            #find no of resources used                              # Resource count grows to fit whatever is now unavoidably concurrent. 
            occ = _occupied_count(ops_of_type, step)                            
            if occ > resource_count[res_type]:
                resource_count[res_type] = occ

            # Positive-slack operations: schedule now only if it fits within
            # the current resource count; otherwise defer (use up slack).
            positive_slack.sort(key=lambda o: (t_l[o.id] - step, o.id))  # least slack first
            for op in positive_slack:                                               
                occ = _occupied_count(ops_of_type, step)
                if occ < resource_count[res_type]:
                    op.start_time = step                #if current needed resource count < instruction having positive slack may also start now but also note ,current code doesnt have a limit on the max resources used. 
                    remaining.discard(op.id)    

        step += 1

    # Sink starts right after all its predecessors finish.
    sink = dfg.operations[dfg.sink_id]
    sink.start_time = max(
        dfg.operations[pred_id].start_time + dfg.operations[pred_id].delay
        for pred_id in sink.predecessors
    )

    assert dfg.latency() == lambda_bound, (
        "List_R produced a schedule longer than the ASAP-derived bound -- bug."
    )

    return {
        "lambda": lambda_bound,
        "t_l": t_l,
        "resource_count": resource_count,
    }
