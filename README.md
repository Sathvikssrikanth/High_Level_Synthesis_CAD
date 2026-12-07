# Datapath Synthesis from a DFG (HLS)

A Python-based High-Level Synthesis (HLS) tool that converts a Data Flow Graph (DFG) into a hardware datapath through scheduling, functional-unit binding, register binding and steering logic generation.

**Language:** Python 3

## Overview

The tool takes a DFG described in JSON format and automatically generates an optimized datapath while maintaining minimum execution latency and sharing hardware resources wherever possible.

## Features

- DFG construction from JSON input
- Dependency analysis and topological ordering
- ASAP and ALAP scheduling
- List_R resource-constrained scheduling
- Functional-unit binding using conflict graphs and greedy graph colouring
- Register binding using variable lifetimes and the Left-Edge algorithm
- Steering logic and multiplexer generation
- Datapath visualization using Graphviz
- Automatic generation of reports and netlists

## Key Concepts

| Concept | Algorithm / Technique |
|---|---|
| Scheduling | ASAP, ALAP, List_R |
| Functional Unit Binding | Conflict Graph + Greedy Graph Colouring |
| Register Binding | Variable Lifetime Analysis + Left-Edge Algorithm |
| Steering Logic | Multiplexer Generation |
| Datapath Visualization | Graphviz |

## Project Structure

| File | Description |
|---|---|
| `main.py` | Main execution flow |
| `dfg.py` | DFG construction and dependency analysis |
| `scheduler.py` | ASAP, ALAP and List_R scheduling |
| `fu_binding.py` | Functional-unit allocation |
| `register_binding.py` | Register allocation |
| `graph_utils.py` | Graph algorithms and interval colouring |
| `steering_logic.py` | Mux and steering logic generation |
| `datapath.py` | Datapath, reports and netlist generation |

## Input and Output

- **Input:** JSON files describing operations, operands, delays and input arrival times.
- **Output:** Scheduling report, functional-unit and register bindings, compact netlist, detailed netlist and datapath diagram.

Three sample DFGs are included for testing.

## Technologies

- Python 3 (Standard Library)
- High-Level Synthesis (HLS)
- Data Flow Graphs
- Graph Algorithms
- Resource Sharing
- Graphviz
