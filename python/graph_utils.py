


def intervals_overlap(a, b):

    a_start, a_end = a
    b_start, b_end = b
    return not (a_end < b_start or b_end < a_start)


def build_conflict_graph(intervals):

    ids = list(intervals.keys())
    adjacency = {item_id: set() for item_id in ids}

    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            id_a, id_b = ids[i], ids[j]
            if intervals_overlap(intervals[id_a], intervals[id_b]):
                adjacency[id_a].add(id_b)
                adjacency[id_b].add(id_a)

    return adjacency


def greedy_color(adjacency):

    order = sorted(adjacency.keys(), key=lambda x: len(adjacency[x]), reverse=True)

    color_of = {}
    for item_id in order:
        used_colors = {
            color_of[neighbor]
            for neighbor in adjacency[item_id]
            if neighbor in color_of
        }
        color = 0
        while color in used_colors:
            color += 1
        color_of[item_id] = color

    return color_of


def left_edge(intervals):

    ordered_ids = sorted(intervals.keys(), key=lambda x: (intervals[x][0], intervals[x][1]))

    track_last_end = []   # track_last_end[i] = end time of last interval on track i
    reg_of = {}

    for item_id in ordered_ids:
        start, end = intervals[item_id]
        placed = False
        for track_index, last_end in enumerate(track_last_end):
            if last_end < start:
                track_last_end[track_index] = end
                reg_of[item_id] = track_index
                placed = True
                break
        if not placed:
            track_last_end.append(end)
            reg_of[item_id] = len(track_last_end) - 1

    return reg_of


def num_colors_used(color_of):

    return len(set(color_of.values())) if color_of else 0
