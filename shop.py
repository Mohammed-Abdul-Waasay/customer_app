"""Customer-only business logic and isolated, atomic text-file persistence."""
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from uuid import uuid4
import json
import math
import os
import re
import secrets
import tempfile

from dsa import (DoublyLinkedList, CircularLinkedList, PriceBST, linear_search,
                 binary_search, bubble_sort, insertion_sort, build_graph, bfs, dfs,
                 intersection, shortlist)

DATABASE = (Path(tempfile.gettempdir()) / "tidewise-customer" / "customer_data.txt"
            if os.environ.get("VERCEL") == "1"
            else Path(__file__).resolve().parent / "customer_data.txt")
DEFAULT_NEEDS = {"tank_min": 20, "tank_max": 200, "temp_min": 20, "temp_max": 28,
                 "ph_min": 6, "ph_max": 8.2, "budget_min": 0, "budget_max": 80, "zone": "any"}
CARE = ["Review your water readings", "Inspect the filter and heater",
        "Review your feeding routine", "Check aquarium surfaces"]

# Synthetic catalogue for the coursework demo. Independent of fish_records.txt.
SEED = [
    (101, "Zebra Danio", 40, 140, 20, 26, 6.5, 8, "top", 1800, 12, "#d6a749"),
    (102, "Guppy", 20, 100, 22, 28, 7, 8.2, "top", 1200, 18, "#ed947f"),
    (103, "Goldfish", 80, 250, 16, 22, 6.8, 8, "mid", 2000, 8, "#e9a23b"),
    (104, "Neon Tetra", 40, 120, 22, 27, 6, 7.5, "mid", 1000, 24, "#5ab7d0"),
    (105, "Betta", 20, 80, 24, 29, 6.5, 7.8, "top", 2500, 6, "#c576bc"),
    (106, "Oscar", 200, 500, 22, 28, 6.5, 8, "mid", 6500, 3, "#8c9ba0"),
    (107, "Corydoras Catfish", 40, 180, 22, 27, 6.2, 7.8, "bottom", 2200, 10, "#ae9a7a"),
    (108, "Angelfish", 120, 300, 24, 29, 6.4, 7.8, "mid", 3800, 5, "#b9bbcc"),
    (109, "Rainbowfish", 80, 220, 23, 28, 6.8, 8, "mid", 3000, 8, "#df978e"),
    (110, "Harlequin Rasbora", 40, 160, 22, 28, 6, 7.6, "mid", 1600, 16, "#c49372"),
    (111, "Kuhli Loach", 60, 180, 24, 29, 6, 7.5, "bottom", 2800, 7, "#d6ac62"),
    (112, "Platy", 40, 140, 22, 28, 7, 8.2, "top", 1800, 14, "#d58566"),
]
CATALOGUE = [dict(zip(("id", "name", "tank_min", "tank_max", "temp_min", "temp_max", "ph_min",
                       "ph_max", "zone", "price_cents", "stock", "color"), row)) for row in SEED]


class Conflict(ValueError):
    pass


def money_cents(value):
    if isinstance(value, bool) or not re.fullmatch(r"\d{1,7}(?:\.\d{1,2})?", str(value)):
        raise ValueError("Use an amount with at most two decimal places.")
    return int(Decimal(str(value)) * 100)


def parse_needs(raw):
    if not isinstance(raw, dict):
        raise ValueError("Enter your aquarium requirements.")
    output = {}
    for field in ("tank_min", "tank_max", "temp_min", "temp_max", "ph_min", "ph_max"):
        value = raw.get(field)
        if isinstance(value, bool) or value is None or str(value).strip() == "":
            raise ValueError("Fill both endpoints of each aquarium range.")
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise ValueError("Aquarium ranges must contain numbers.")
        if not math.isfinite(number):
            raise ValueError("Use finite numbers for your aquarium ranges.")
        output[field] = number
    if output["tank_min"] <= 0:
        raise ValueError("Tank volume must be greater than zero.")
    
    if not 0 <= output["ph_min"] <= output["ph_max"] <= 14:
        raise ValueError("Enter a pH range between 0 and 14.")
    
    if any(output[f + "_min"] > output[f + "_max"] for f in ("tank", "temp")):
        raise ValueError("A range minimum cannot exceed its maximum.")
    
    for field in ("budget_min", "budget_max"):
        output[field] = money_cents(raw.get(field)) / 100

    if output["budget_min"] > output["budget_max"]:
        raise ValueError("The minimum price cannot exceed the maximum price.")
    output["zone"] = raw.get("zone")

    if output["zone"] not in ("any", "top", "mid", "bottom"):
        raise ValueError("Choose Any, Top, Mid or Bottom for swimming zone.")
    
    return output


def available(catalogue, needs):
    within_budget, visited = PriceBST(catalogue).between(money_cents(needs["budget_min"]), money_cents(needs["budget_max"]))
    return [f for f in within_budget if f["stock"] > 0 and intersection([f], needs)], visited


def discover(catalogue, body):
    needs = parse_needs(body.get("needs", DEFAULT_NEEDS))
    fishes, visited = available(catalogue, needs)
    query = str(body.get("query", "")).strip()
    search_count, preparation = 0, 0
    if query:
        if query.lstrip("#").isdigit():
            preparation = insertion_sort(fishes, "id")
            fish, search_count = binary_search(fishes, int(query.lstrip("#")))
            fishes = [fish] if fish else []
        else:
            fishes, search_count = linear_search(fishes, query, partial=True)
    key = body.get("sort", "price_cents")
    if key not in ("price_cents", "tank_min", "temp_min", "name"):
        raise ValueError("Choose a supported catalogue ordering.")
    sorter = bubble_sort if key == "price_cents" else insertion_sort
    comparisons = sorter(fishes, key)
    return {"fishes": fishes, "needs": needs, "budget_nodes_visited": visited,
            "search_comparisons": search_count, "search_preparation": preparation,
            "sort_comparisons": comparisons}


def match(catalogue, body):
    needs = parse_needs(body.get("needs", DEFAULT_NEEDS))
    fishes, _ = available(catalogue, needs)
    graph = build_graph(fishes, needs)
    method = body.get("method", "bfs")
    if method not in ("bfs", "dfs"):
        raise ValueError("Choose BFS or DFS.")
    requested = body.get("start")
    start = requested if type(requested) is int and requested in graph else next(iter(graph), None)
    if start is None:
        return {"fishes": [], "edges": [], "start": None, "order": [], "levels": {},
                "direct": [], "indirect": [], "group": [], "shared": None, "method": method}
    breadth, levels = bfs(graph, start)
    order = breadth if method == "bfs" else dfs(graph, start)
    group, shared = shortlist(fishes, order, needs)
    return {"fishes": fishes, "edges": [[a, b] for a in graph for b in graph[a] if a < b],
            "start": start, "order": order, "levels": levels, "method": method,
            "direct": graph[start], "indirect": [fid for fid in breadth if levels[fid] > 1],
            "group": group, "shared": shared}


class Store:
    def __init__(self, path=DATABASE):
        self.path = Path(path)

    def read(self):
        if not self.path.exists():
            self.write({"catalogue": deepcopy(CATALOGUE), "customers": {}})
        try:
            content = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(content.get("catalogue"), list) or not isinstance(content.get("customers"), dict):
                raise ValueError("Invalid customer database structure.")
            return content
        except (ValueError, TypeError, AttributeError) as exc:
            raise ValueError("Cannot read customer_data.txt. The existing file has been preserved.") from exc

    def write(self, content):
        raw = json.dumps(content, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.path.parent, delete=False) as stream:
                temporary = stream.name
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
        finally:
            if temporary and os.path.exists(temporary):
                os.unlink(temporary)

    def customer(self, token=None):
        content = self.read()
        if token not in content["customers"]:
            token = secrets.token_hex(24)
            content["customers"][token] = {"basket": [], "needs": deepcopy(DEFAULT_NEEDS), "orders": [],
                                            "care_index": 0, "care_cycles": 0, "version": 0}
            self.write(content)
        return token, self.snapshot(content, token)

    def snapshot(self, content, token):
        customer = content["customers"][token]
        by_id = {fish["id"]: fish for fish in content["catalogue"]}
        basket = DoublyLinkedList(customer["basket"])
        items = [{**by_id[item["fish_id"]], "quantity": item["quantity"],
                  "line_total_cents": by_id[item["fish_id"]]["price_cents"] * item["quantity"]}
                 for item in basket.values()]
        cycle = CircularLinkedList(CARE, customer["care_index"])
        return {"catalogue": content["catalogue"], "basket": items,
                "basket_total_cents": sum(item["line_total_cents"] for item in items),
                "basket_links": basket.links(), "group_shared": intersection(items, customer["needs"]) if items else None,
                "needs": customer["needs"], "orders": customer["orders"], "version": customer["version"],
                "care": {"tasks": CARE, "current": cycle.current.value, "index": cycle.index,
                         "cycles": customer["care_cycles"]}}

    def act(self, token, body):
        content = self.read()
        if token not in content["customers"]:
            raise Conflict("Your local session expired. Refresh the page.")
        customer = content["customers"][token]
        if type(body.get("version")) is not int or body["version"] != customer["version"]:
            raise Conflict("This basket changed in another tab. Refresh before continuing.")
        action = body.get("action")
        if action == "needs":
            customer["needs"] = parse_needs(body.get("needs"))
        elif action in ("basket_add", "basket_set"):
            fid, quantity = body.get("fish_id"), body.get("quantity")
            if type(fid) is not int or type(quantity) is not int or quantity < 0 or quantity > 999:
                raise ValueError("Choose a whole-number quantity between 0 and 999.")
            fish = next((f for f in content["catalogue"] if f["id"] == fid), None)
            if fish is None:
                raise ValueError("That fish is not in the shop catalogue.")
            basket = DoublyLinkedList(customer["basket"])
            item = basket.find(lambda row: row["fish_id"] == fid)
            final = quantity + (item["quantity"] if item else 0) if action == "basket_add" else quantity
            if final > fish["stock"]:
                raise ValueError(f"Only {fish['stock']} {fish['name']} remain available. Update your quantity.")
            if final == 0:
                basket.remove(lambda row: row["fish_id"] == fid)
            elif item:
                item["quantity"] = final
            else:
                basket.append({"fish_id": fid, "quantity": final})
            customer["basket"] = basket.values()
        elif action == "care_complete":
            cycle = CircularLinkedList(CARE, customer["care_index"])
            customer["care_index"] = cycle.advance()
            if cycle.index == 0:
                customer["care_cycles"] += 1
        elif action == "order":
            name, phone = body.get("name"), body.get("phone")
            if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
                raise ValueError("Enter your name (up to 80 characters).")
            if not isinstance(phone, str) or not re.fullmatch(r"\+?[0-9 ()-]{7,30}", phone.strip()) or not 7 <= len(re.sub(r"\D", "", phone)) <= 15:
                raise ValueError("Enter a contact number containing 7-15 digits.")
            if not customer["basket"]:
                raise ValueError("Add at least one fish before submitting a request.")
            items = []
            for row in DoublyLinkedList(customer["basket"]).values():
                fish = next(f for f in content["catalogue"] if f["id"] == row["fish_id"])
                if row["quantity"] > fish["stock"]:
                    raise ValueError(f"{fish['name']} stock changed. Update your basket before requesting.")
                items.append({"fish_id": fish["id"], "name": fish["name"], "quantity": row["quantity"],
                              "unit_price_cents": fish["price_cents"], "line_total_cents": fish["price_cents"] * row["quantity"]})
            for row in customer["basket"]:
                next(f for f in content["catalogue"] if f["id"] == row["fish_id"])["stock"] -= row["quantity"]
            history = DoublyLinkedList(customer["orders"])
            history.append({"id": "TW-" + uuid4().hex[:10].upper(), "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                            "status": "Request received", "name": name.strip(), "phone": phone.strip(), "items": items,
                            "total_cents": sum(item["line_total_cents"] for item in items)})
            customer["orders"], customer["basket"] = history.values(), []
        else:
            raise ValueError("Unknown customer action.")
        customer["version"] += 1
        self.write(content)
        return self.snapshot(content, token)


def lab(catalogue, customer, body):
    target = body.get("fish_id", 104)
    if type(target) is not int or target <= 0:
        raise ValueError("Enter a positive fish ID to compare the searches.")
    key = body.get("key", "price_cents")
    if key not in ("price_cents", "tank_min", "temp_min"):
        raise ValueError("Choose price, tank minimum or temperature minimum.")
    linear, lc = linear_search(catalogue, target, "id")
    ordered = list(catalogue)
    preparation = insertion_sort(ordered, "id")
    binary, bc = binary_search(ordered, target)
    a, b = list(catalogue), list(catalogue)
    bubble, insertion = bubble_sort(a, key), insertion_sort(b, key)
    tree = PriceBST(catalogue)
    prices, visited = tree.between(money_cents(customer["needs"]["budget_min"]), money_cents(customer["needs"]["budget_max"]))
    return {"size": len(catalogue), "target": target, "key": key, "linear": lc, "binary": bc,
            "preparation": preparation, "bubble": bubble, "insertion": insertion,
            "found": bool(linear) and binary is not None, "sorted_ids": [f["id"] for f in a],
            "tree": tree.nodes(), "tree_visited": visited, "budget_ids": [f["id"] for f in prices],
            "basket_links": DoublyLinkedList(customer["basket"]).links(),
            "care_links": [{"task": task, "next": CARE[(i + 1) % len(CARE)]} for i, task in enumerate(CARE)]}
