"""Run: python -m unittest discover -s customer_app -p test_*.py -v"""
from copy import deepcopy
from http.cookies import SimpleCookie
from http.server import HTTPServer
import json
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from dsa import (DoublyLinkedList, CircularLinkedList, PriceBST, linear_search, binary_search,
                 bubble_sort, insertion_sort, build_graph, bfs, dfs, intersection, shortlist)
from shop import Store, Conflict, DEFAULT_NEEDS, CATALOGUE, CARE, discover, match, lab, parse_needs
from server import Handler, LocalServer


class StructureTests(unittest.TestCase):
    def test_basket_links_and_reverse_navigation(self):
        basket = DoublyLinkedList([{"fish_id": i} for i in (1, 2, 3)])
        self.assertTrue(basket.remove(lambda item: item["fish_id"] == 2))
        self.assertEqual(basket.links(), [{"fish_id": 1, "previous": None, "next": 3},
                                         {"fish_id": 3, "previous": 1, "next": None}])
        self.assertEqual([row["fish_id"] for row in basket.values(reverse=True)], [3, 1])
        basket.remove(lambda item: item["fish_id"] == 1)
        basket.remove(lambda item: item["fish_id"] == 3)
        self.assertIsNone(basket.head)
        self.assertIsNone(basket.tail)
        self.assertEqual(basket.size, 0)

    def test_care_wraps_to_head(self):
        care = CircularLinkedList(CARE, 3)
        self.assertEqual(care.advance(), 0)
        self.assertIs(care.current, care.head)

    def test_price_tree_duplicate_prices_and_inclusive_query(self):
        tree = PriceBST(CATALOGUE)
        fishes, visited = tree.between(1800, 1800)
        self.assertEqual({f["id"] for f in fishes}, {101, 112})
        self.assertEqual(visited, [1800])
        self.assertEqual([node["price"] for node in tree.nodes()], sorted({f["price_cents"] for f in CATALOGUE}))

    def test_searches_and_sorts_handle_same_input(self):
        source = list(reversed(CATALOGUE))
        for key in ("price_cents", "tank_min", "temp_min"):
            a, b = list(source), list(source)
            bubble_sort(a, key)
            insertion_sort(b, key)
            self.assertEqual(a, sorted(source, key=lambda f: f[key]))
            self.assertEqual(a, b)
        ordered = list(source)
        insertion_sort(ordered, "id")
        self.assertEqual(binary_search(ordered, 104)[0]["id"], 104)
        self.assertIsNone(binary_search(ordered, 999)[0])
        matches, count = linear_search(source, "tetra", partial=True)
        self.assertEqual([f["id"] for f in matches], [104])
        self.assertEqual(count, len(source))

    def test_graph_group_intersections_not_transitive_reachability(self):
        fishes = [{**CATALOGUE[0], "id": fid, "tank_min": low, "tank_max": high, "zone": "mid",
                   "temp_min": 22, "temp_max": 26, "ph_min": 6.5, "ph_max": 7.5}
                  for fid, low, high in ((1, 20, 60), (2, 50, 100), (3, 90, 150))]
        graph = build_graph(fishes, DEFAULT_NEEDS)
        self.assertEqual(graph, {1: [2], 2: [1, 3], 3: [2]})
        for order in (bfs(graph, 1)[0], dfs(graph, 1)):
            group, shared = shortlist(fishes, order, DEFAULT_NEEDS)
            self.assertEqual([f["id"] for f in group], [1, 2])
            self.assertEqual((shared["tank_min"], shared["tank_max"]), (50, 60))
        fishes[1]["ph_min"] = 8
        self.assertEqual(build_graph(fishes, DEFAULT_NEEDS)[1], [])

    def test_filters_search_budget_and_matching(self):
        needs = {**DEFAULT_NEEDS, "budget_max": 20, "zone": "top"}
        data = discover(CATALOGUE, {"needs": needs, "query": "", "sort": "price_cents"})
        self.assertEqual([f["id"] for f in data["fishes"]], [102, 101, 112])
        self.assertEqual(discover(CATALOGUE, {"query": "#104"})["fishes"][0]["id"], 104)
        result = match(CATALOGUE, {"needs": needs, "start": 102, "method": "bfs"})
        self.assertEqual(set(result["direct"]), {101, 112})
        self.assertIsNotNone(result["shared"])
        for fish in result["group"]:
            self.assertEqual(fish["zone"], "top")
        with self.assertRaises(ValueError):
            parse_needs({**DEFAULT_NEEDS, "ph_min": 9, "ph_max": 6})
        with self.assertRaises(ValueError):
            parse_needs({**DEFAULT_NEEDS, "tank_min": float("nan")})


class CustomerTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "customer_data.txt"
        self.store = Store(self.path)
        self.token, self.snapshot = self.store.customer()

    def act(self, action, **values):
        self.snapshot = self.store.act(self.token, {"action": action, "version": self.snapshot["version"], **values})
        return self.snapshot

    def test_basket_quantity_and_session_restart(self):
        self.act("basket_add", fish_id=104, quantity=2)
        self.act("basket_add", fish_id=104, quantity=1)
        self.assertEqual(self.snapshot["basket_total_cents"], 3000)
        restarted = Store(self.path)
        token, snapshot = restarted.customer(self.token)
        self.assertEqual(token, self.token)
        self.assertEqual(snapshot["basket"][0]["quantity"], 3)
        self.act("basket_set", fish_id=104, quantity=0)
        self.assertEqual(self.snapshot["basket"], [])

    def test_customer_isolation_and_private_history(self):
        self.act("basket_add", fish_id=104, quantity=1)
        self.act("order", name="Demo Customer", phone="0500000000")
        other, snapshot = self.store.customer()
        self.assertNotEqual(other, self.token)
        self.assertEqual(snapshot["orders"], [])
        self.assertEqual(snapshot["basket"], [])
        self.assertNotIn("0500000000", json.dumps(snapshot))

    def test_order_uses_server_prices_and_reserves_stock(self):
        self.act("basket_add", fish_id=104, quantity=2)
        result = self.act("order", name="Demo Customer", phone="0500000000")
        self.assertEqual(result["orders"][0]["total_cents"], 2000)
        self.assertEqual(result["basket"], [])
        self.assertEqual(next(f for f in result["catalogue"] if f["id"] == 104)["stock"], 22)
        _, restarted = Store(self.path).customer(self.token)
        self.assertEqual(restarted["orders"], result["orders"])
        self.assertEqual(restarted["orders"][0]["status"], "Request received")

    def test_competing_order_cannot_exceed_stock(self):
        other, second = self.store.customer()
        self.act("basket_add", fish_id=106, quantity=3)
        second = self.store.act(other, {"action": "basket_add", "version": second["version"], "fish_id": 106, "quantity": 1})
        self.act("order", name="First", phone="0500000000")
        before = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError, "stock changed"):
            self.store.act(other, {"action": "order", "version": second["version"], "name": "Second", "phone": "0500000000"})
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.store.customer(other)[1]["basket"][0]["quantity"], 1)

    def test_validation_duplicate_submission_and_disk_failure(self):
        self.act("basket_add", fish_id=104, quantity=1)
        before = self.path.read_bytes()
        with self.assertRaises(ValueError):
            self.act("order", name="", phone="0500000000")
        self.assertEqual(self.path.read_bytes(), before)
        with patch("shop.os.replace", side_effect=OSError("Disk unavailable")), self.assertRaises(OSError):
            self.act("order", name="Demo", phone="0500000000")
        self.assertEqual(self.path.read_bytes(), before)
        version = self.snapshot["version"]
        self.act("order", name="Demo", phone="0500000000")
        with self.assertRaises(Conflict):
            self.store.act(self.token, {"action": "order", "version": version, "name": "Demo", "phone": "0500000000"})
        self.assertEqual(len(self.store.customer(self.token)[1]["orders"]), 1)

    def test_care_persists_and_wraps(self):
        for _ in CARE:
            self.act("care_complete")
        _, state = Store(self.path).customer(self.token)
        self.assertEqual(state["care"]["index"], 0)
        self.assertEqual(state["care"]["cycles"], 1)

    def test_clo_lab_is_computed_from_actual_inputs(self):
        content = self.store.read()
        result = lab(content["catalogue"], content["customers"][self.token], {"fish_id": 104, "key": "price_cents"})
        self.assertEqual(result["linear"], 12)
        self.assertTrue(result["found"])
        self.assertEqual(result["size"], 12)
        self.assertEqual(len(result["tree"]), 11)
        self.assertEqual(result["care_links"][-1]["next"], CARE[0])

    def test_corrupt_file_is_not_replaced(self):
        self.path.write_text("broken", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "preserved"):
            self.store.customer(self.token)
        self.assertEqual(self.path.read_text(), "broken")


class HttpTests(unittest.TestCase):
    def test_api_cookie_isolation_static_whitelist_and_customer_only_actions(self):
        with tempfile.TemporaryDirectory() as directory:
            class TestHandler(Handler):
                store = Store(Path(directory) / "customer_data.txt")

                def log_message(self, *args):
                    pass
            server = LocalServer(("127.0.0.1", 0), TestHandler)
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{server.server_port}"
            try:
                with urlopen(base + "/api/state") as response:
                    state = json.load(response)
                    cookie = SimpleCookie(response.headers["Set-Cookie"])
                    self.assertIn("HttpOnly", response.headers["Set-Cookie"])
                    header = "tidewise_customer=" + cookie["tidewise_customer"].value
                body = {"action": "basket_add", "version": state["version"], "fish_id": 104, "quantity": 2}
                request = Request(base + "/api/action", data=json.dumps(body).encode(),
                                  headers={"Content-Type": "application/json", "Cookie": header}, method="POST")
                with urlopen(request) as response:
                    self.assertEqual(json.load(response)["basket_total_cents"], 2000)
                with urlopen(base + "/api/state") as response:
                    self.assertEqual(json.load(response)["basket"], [])
                with self.assertRaises(HTTPError) as error:
                    urlopen(base + "/customer_data.txt")
                self.assertEqual(error.exception.code, 404)
                with self.assertRaises(HTTPError) as error:
                    urlopen(Request(base + "/api/catalogue", data=b"{}", method="PUT"))
                self.assertEqual(error.exception.code, 405)
                with urlopen(base + "/") as response:
                    self.assertIn(b"Tidewise Customer Shop", response.read())
                for resource in ("/style.css", "/app.js"):
                    with urlopen(base + resource) as response:
                        self.assertEqual(response.status, 200)
            finally:
                server.shutdown()
                server.server_close()
                thread.join()


if __name__ == "__main__":
    unittest.main()
