import json

MULT_TYPE = "mult"                  #the design has only two physical FU types. Multiplier and FU.
ALU_RESOURCE_CLASS = "alu"


def resource_class_of(op_type):
    """Maps an operation's own type to its physical resource class."""
    return MULT_TYPE if op_type == MULT_TYPE else ALU_RESOURCE_CLASS     #"mult" maps to mult and everything else (add, sub, compare...) maps to alu.
                                                                         #ALU does add/sub/compare through a select line, so they share one unit.

def display_label(op):
    
    if op.type == MULT_TYPE:
        return "MULT"                                                   # only for reports. It returns "MULT" or "ALU(add)" depending on operation type
    return f"ALU({op.type})"


class Operation:                                                         # class to define every individual operation

    def __init__(self, op_id, op_type, delay):
        self.id = op_id
        self.type = op_type          # the operation's own opcode, e.g. "mult", "add", "sub"; "nop" for source/sink
        self.delay = delay           # execution delay in cycles
        self.operands = []           # ordered list: internal op ids and/or external input names
        self.predecessors = []       # derived: subset of operands that are internal op ids
        self.successors = []         # list of Operation ids (derived)
        self.start_time = None       # filled in by scheduler.py

    def is_nop(self):
        return self.type == "nop"

    def resource_class(self):
        return resource_class_of(self.type)

    def external_operands(self):
        return [o for o in self.operands if o not in self.predecessors]

    def __repr__(self):
        st = self.start_time if self.start_time is not None else "?"
        return f"Operation({self.id}, type={self.type}, delay={self.delay}, start={st})"


class DFG:                      # a DFG. contains all the operations and source , sink and external input arrival time for them
    

    SOURCE_ID = "v0"
    SINK_ID = "v_sink"

    def __init__(self):
        self.operations = {}          # id -> Operation
        self.source_id = None
        self.sink_id = None
        self.input_arrival = {}       # external input name -> explicit early-arrival step

    # ---- construction -----------------------------------------------

    def add_operation(self, op):
        if op.id in self.operations:
            raise ValueError(f"Duplicate operation id: {op.id}")
        self.operations[op.id] = op

    def finalize(self):                                             # add predecessor and successor of each operation 
        self._derive_predecessors()                                 # and source and sink node with NOP to the entire DFG 
        self._derive_successors()
        self._insert_source_and_sink()
        self._check_acyclic()                                       # also check that the DFG entered isn not cyclic and goes in one direction only

    # ---- internal build steps -----------------------------------------

    def _derive_predecessors(self):                                 # for each operation , finds is the operand (input) of this operation matches with any operation / node number 
        for op in self.operations.values():
            op.predecessors = [o for o in op.operands if o in self.operations]

    def _derive_successors(self):                                   # for each operation , check is the outout of this operation goes to the opration 
        for op in self.operations.values():
            op.successors = []
        for op in self.operations.values():
            for pred_id in op.predecessors:
                self.operations[pred_id].successors.append(op.id)

    def _insert_source_and_sink(self):
        real_ops = list(self.operations.values())

        sources = [op for op in real_ops if not op.predecessors]   #  finds the operation having empty predecessors
        sinks = [op for op in real_ops if not op.successors]        # finds the operation having empty successors

        if not sources:
            raise ValueError("DFG has no source operations (cycle in operands?)")  # In a valid DAG, there must be at least one root node that needs no prior operations to run
        if not sinks:
            raise ValueError("DFG has no sink operations (cycle in successors?)")   # If every node has an outgoing connection back into the graph, execution can never finish.

        source_nop = Operation(self.SOURCE_ID, "nop", 0)  #id, type , delay
        sink_nop = Operation(self.SINK_ID, "nop", 0)

        for op in sources:                             # connecting the source to initial operation 
            op.predecessors.append(self.SOURCE_ID)    # setting predecessors for operations running on extrnal values as v0
            source_nop.successors.append(op.id)       # setting successors for v0 as  operations running on extrnal values

        for op in sinks:                                # connecting last operation to sink 
            op.successors.append(self.SINK_ID)          # setting last operations successor as sink 
            sink_nop.predecessors.append(op.id)         # setting predecessor for sink as the last operation ids

        self.add_operation(source_nop)                  # Adds the source nop stage to dfg
        self.add_operation(sink_nop)                    # adds the sink nop stage to dfg 
        self.source_id = self.SOURCE_ID
        self.sink_id = self.SINK_ID

    def _check_acyclic(self):
        """Raises ValueError if the graph is not a DAG."""
        WHITE, GRAY, BLACK = 0, 1, 2
        color = {op_id: WHITE for op_id in self.operations}

        def visit(op_id, stack):
            color[op_id] = GRAY
            for succ_id in self.operations[op_id].successors:
                if color[succ_id] == GRAY:
                    cycle = " -> ".join(stack + [succ_id])
                    raise ValueError(f"DFG contains a cycle: {cycle}")
                if color[succ_id] == WHITE:
                    visit(succ_id, stack + [succ_id])
            color[op_id] = BLACK

        for op_id in self.operations:
            if color[op_id] == WHITE:
                visit(op_id, [op_id])

    # ---- queries --------------------------------------------------------

    def topological_order(self):
        """Returns operation ids in a valid topological order."""
        in_degree = {op_id: 0 for op_id in self.operations}
        for op in self.operations.values():
            for succ_id in op.successors:
                in_degree[succ_id] += 1

        queue = [op_id for op_id, deg in in_degree.items() if deg == 0]
        order = []
        while queue:
            op_id = queue.pop(0)
            order.append(op_id)
            for succ_id in self.operations[op_id].successors:
                in_degree[succ_id] -= 1
                if in_degree[succ_id] == 0:
                    queue.append(succ_id)

        if len(order) != len(self.operations):
            raise ValueError("Topological sort failed -- graph is not a DAG")
        return order

    def non_nop_operations(self):
        """All operations excluding the source/sink NOPs."""
        return [op for op in self.operations.values() if not op.is_nop()]

    def operations_by_resource_class(self):
        by_class = {}
        for op in self.non_nop_operations():
            by_class.setdefault(op.resource_class(), []).append(op)
        return by_class                     #by_type={'mult': [v1, v2, v3], 'alu': [v4]}

    def latency(self):                      #latency() computes sink.start_time - source.start_time.
        src = self.operations[self.source_id]
        sink = self.operations[self.sink_id]
        if src.start_time is None or sink.start_time is None:
            raise ValueError("DFG is not scheduled yet -- start_time is missing")
        return sink.start_time - src.start_time


# ---- loading ------------------------------------------------------------

def load_dfg(filepath):
    """
    Loads a DFG from a JSON file matching the schema documented at the top
    of this module. Returns a finalized DFG instance.
    """
    with open(filepath, "r") as f:
        data = json.load(f)

    if "operations" not in data:
        raise ValueError("Input JSON missing required 'operations' key")

    dfg = DFG()

    for op_data in data["operations"]:                              # check id each operation in json file has non empty id and type of operation 
        for field in ("id", "type"):                                # the id and type of operation are 2 compulsory inputs for each operation 
            if field not in op_data:
                raise ValueError(f"Operation entry missing required field '{field}': {op_data}")

        op = Operation(                                             # reading json file and storing each node as an object of data type "Operation"
            op_id=op_data["id"],
            op_type=str(op_data["type"]).lower(),
            delay=op_data.get("delay", 1),
        )
        op.operands = list(op_data.get("operands", []))
        dfg.add_operation(op)

    dfg.input_arrival = {str(k): v for k, v in data.get("input_arrival", {}).items()}   # mention  the arrival time of each external input and store it in the dfg object

    dfg.finalize()              # add predecessor , successor to each operation and also add source and sink nodes to the dfg  
    return dfg                  # return the constructed dfg


