import sys
import os
import shutil
import subprocess

from dfg import load_dfg
from scheduler import schedule_dfg
from fu_binding import bind_functional_units, validate_against_schedule
from register_binding import bind_registers
from steering_logic import generate_steering_logic
from datapath import build_datapath


def run(input_path, output_dir="output"):
    os.makedirs(output_dir, exist_ok=True)

    dfg = load_dfg(input_path)

    # run the stages in order

    sched_result = schedule_dfg(dfg)
    fu_binding, instance_counts = bind_functional_units(dfg)
    reg_binding, num_registers, primary_outputs = bind_registers(dfg)
    steering = generate_steering_logic(dfg, fu_binding, reg_binding)

    # coloring should need exactly as many units as List_R found
    mismatches = validate_against_schedule(instance_counts, sched_result["resource_count"])
    if mismatches:
        print("WARNING: FU-binding instance counts differ from List_R's resource_count:")
        for res_type, (expected, actual) in mismatches.items():
            print(f"  {res_type}: expected {expected}, coloring used {actual}")

    result = build_datapath(
        dfg, sched_result, fu_binding, instance_counts,
        reg_binding, num_registers, primary_outputs, steering,
    )

    report_path = os.path.join(output_dir, "report.txt")
    netlist_path = os.path.join(output_dir, "detailed_netlist.txt")
    dot_path = os.path.join(output_dir, "datapath.dot")
    compact_path = os.path.join(output_dir, "netlist.txt")

    with open(report_path, "w") as f:
        f.write(result["report"])
    with open(netlist_path, "w") as f:
        f.write(result["netlist_text"])
    with open(dot_path, "w") as f:
        f.write(result["dot"])

    with open(compact_path, "w") as f:
        f.write(result["compact_netlist"] + "\n")

    print(result["report"])
    print(f"\nWritten: {report_path}")
    print(f"Written: {netlist_path}")
    print(f"Written: {dot_path}")
    print(f"Written: {compact_path}")

    # render the diagram only if graphviz is installed
    png_path = os.path.join(output_dir, "datapath.png")
    if shutil.which("dot"):
        try:
            subprocess.run(
                ["dot", "-Tpng", dot_path, "-o", png_path],
                check=True, capture_output=True,
            )
            print(f"Written: {png_path}")
        except subprocess.CalledProcessError as e:
            print(f"WARNING: graphviz failed to render the diagram: {e.stderr.decode(errors='ignore')}")
    else:
        print("(graphviz 'dot' not found on PATH -- skipping .png render; "
              "the .dot file can still be rendered elsewhere.)")

    return {
        "dfg": dfg,
        "sched_result": sched_result,
        "fu_binding": fu_binding,
        "instance_counts": instance_counts,
        "reg_binding": reg_binding,
        "num_registers": num_registers,
        "primary_outputs": primary_outputs,
        "steering": steering,
        "report": result["report"],
        "netlist_text": result["netlist_text"],
        "dot": result["dot"],
        "compact_netlist": result["compact_netlist"],
    }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("usage: python3 main.py <input.json> [output_dir]")
        sys.exit(1)

    input_path = sys.argv[1]
    output_dir = sys.argv[2] if len(sys.argv) > 2 else "output"

    run(input_path, output_dir)