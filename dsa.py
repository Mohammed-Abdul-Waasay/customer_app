"""Actual structures used by the customer app, independent of the keeper app."""
from collections import deque


class Node:
    def __init__(self, value):
        self.value, self.prev, self.next = value, None, None


class DoublyLinkedList:
    def __init__(self, values=()):
        self.head = self.tail = None
        self.size = 0
        for value in values:
            self.append(value)

    def append(self, value):
        node = Node(value)
        node.prev = self.tail
        if self.tail:
            self.tail.next = node
        else:
            self.head = node
        self.tail = node
        self.size += 1

    def find(self, predicate):
        node = self.head
        while node:
            if predicate(node.value):
                return node.value
            node = node.next
        return None

    def remove(self, predicate):
        node = self.head
        while node:
            if predicate(node.value):
                if node.prev:
                    node.prev.next = node.next
                else:
                    self.head = node.next
                if node.next:
                    node.next.prev = node.prev
                else:
                    self.tail = node.prev
                self.size -= 1
                return True
            node = node.next
        return False

    def values(self, reverse=False):
        output, node = [], self.tail if reverse else self.head
        while node:
            output.append(node.value)
            node = node.prev if reverse else node.next
        return output

    def links(self):
        rows, node = [], self.head
        while node:
            rows.append({"fish_id": node.value["fish_id"],
                         "previous": node.prev.value["fish_id"] if node.prev else None,
                         "next": node.next.value["fish_id"] if node.next else None})
            node = node.next
        return rows


class CircularLinkedList:
    def __init__(self, values, index=0):
        nodes = [Node(value) for value in values]
        if not nodes:
            raise ValueError("A care cycle needs at least one task.")
        for i, node in enumerate(nodes):
            node.next = nodes[(i + 1) % len(nodes)]
        self.head = nodes[0]
        self.current = nodes[index % len(nodes)]
        self.index = index % len(nodes)
        self.size = len(nodes)

    def advance(self):
        self.current = self.current.next
        self.index = (self.index + 1) % self.size
        return self.index


def linear_search(items, target, key="name", partial=False):
    matches, comparisons = [], 0
    target = str(target).casefold()
    for item in items:
        comparisons += 1
        value = str(item[key]).casefold()
        if target in value if partial else target == value:
            matches.append(item)
    return matches, comparisons


def binary_search(ordered, target):
    low, high, count = 0, len(ordered) - 1, 0
    while low <= high:
        mid = (low + high) // 2
        count += 1
        if ordered[mid]["id"] == target:
            return ordered[mid], count
        if ordered[mid]["id"] < target:
            low = mid + 1
        else:
            high = mid - 1
    return None, count


def bubble_sort(items, key):
    count = 0
    for i in range(len(items) - 1):
        swapped = False
        for j in range(len(items) - 1 - i):
            count += 1
            if items[j][key] > items[j + 1][key]:
                items[j], items[j + 1] = items[j + 1], items[j]
                swapped = True
        if not swapped:
            break
    return count


def insertion_sort(items, key):
    count = 0
    for i in range(1, len(items)):
        item, j = items[i], i - 1
        while j >= 0:
            count += 1
            if items[j][key] <= item[key]:
                break
            items[j + 1] = items[j]
            j -= 1
        items[j + 1] = item
    return count


class PriceNode:
    def __init__(self, fish):
        self.price = fish["price_cents"]
        self.fishes = [fish]
        self.left = self.right = None


class PriceBST:
    def __init__(self, fishes):
        self.root = None
        for fish in fishes:
            self.insert(fish)

    def insert(self, fish):
        if self.root is None:
            self.root = PriceNode(fish)
            return
        node = self.root
        while True:
            if fish["price_cents"] == node.price:
                node.fishes.append(fish)
                return
            side = "left" if fish["price_cents"] < node.price else "right"
            child = getattr(node, side)
            if child is None:
                setattr(node, side, PriceNode(fish))
                return
            node = child

    def between(self, low, high):
        output, visited = [], []

        def walk(node):
            if node is None:
                return
            visited.append(node.price)
            if low < node.price:
                walk(node.left)
            if low <= node.price <= high:
                output.extend(node.fishes)
            if node.price < high:
                walk(node.right)
        walk(self.root)
        return output, visited

    def nodes(self):
        output = []

        def walk(node, depth, parent):
            if node:
                walk(node.left, depth + 1, node.price)
                output.append({"price": node.price, "ids": [f["id"] for f in node.fishes],
                               "depth": depth, "parent": parent, "position": len(output)})
                walk(node.right, depth + 1, node.price)
        walk(self.root, 0, None)
        return output


def intersection(fishes, needs):
    shared = {key: needs[key] for key in ("tank_min", "tank_max", "temp_min", "temp_max", "ph_min", "ph_max")}
    zones = {"top", "mid", "bottom"} if needs["zone"] == "any" else {needs["zone"]}
    for fish in fishes:
        for factor in ("tank", "temp", "ph"):
            shared[factor + "_min"] = max(shared[factor + "_min"], fish[factor + "_min"])
            shared[factor + "_max"] = min(shared[factor + "_max"], fish[factor + "_max"])
        zones.intersection_update([fish["zone"]])
    if not zones or any(shared[f + "_min"] > shared[f + "_max"] for f in ("tank", "temp", "ph")):
        return None
    return {**shared, "zones": sorted(zones)}


def build_graph(fishes, needs):
    eligible = [fish for fish in fishes if intersection([fish], needs)]
    graph = {fish["id"]: [] for fish in eligible}
    for i, a in enumerate(eligible):
        for b in eligible[i + 1:]:
            if intersection([a, b], needs):
                graph[a["id"]].append(b["id"])
                graph[b["id"]].append(a["id"])
    return graph


def bfs(graph, start):
    if start not in graph:
        return [], {}
    queue, order, levels = deque([start]), [], {start: 0}
    while queue:
        vertex = queue.popleft()
        order.append(vertex)
        for neighbour in graph[vertex]:
            if neighbour not in levels:
                levels[neighbour] = levels[vertex] + 1
                queue.append(neighbour)
    return order, levels


def dfs(graph, start):
    order, seen = [], set()

    def visit(vertex):
        seen.add(vertex)
        order.append(vertex)
        for neighbour in graph[vertex]:
            if neighbour not in seen:
                visit(neighbour)
    if start in graph:
        visit(start)
    return order


def shortlist(fishes, order, needs):
    group, shared = [], None
    by_id = {fish["id"]: fish for fish in fishes}
    # Maintain the group intersection in O(V), rather than rechecking each pair.
    current = dict(needs)
    for fid in order:
        candidate = by_id[fid]
        result = intersection([candidate], current)
        if result is not None:
            group.append(candidate)
            shared = result
            current = {**current, **{k: v for k, v in result.items() if k != "zones"}, "zone": candidate["zone"]}
    return group, shared
