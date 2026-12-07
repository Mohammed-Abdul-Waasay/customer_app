# Tidewise Customer Shop

A separate, customer-only aquarium shop demo. This folder has its own server,
catalogue, data structures, frontend and text database. It does not import or edit
the original Tidewise app or `fish_records.txt`.

The interface follows the original Tidewise dashboard: a dark sidebar, an
overview with saved basket/request statistics, tank-range bars and a care summary,
plus a table-based Fish library. Customer actions and the CLO Lab remain separate
pages in the same workspace.

## Run

From the original project root:

```text
python customer_app/server.py
```

Open **http://localhost:8010**. Keep the terminal open. Ctrl+C stops the server.
Python 3.8+ is sufficient; no packages need installing. If the port is occupied,
use `python customer_app/server.py --port 8011` and open that port instead.
Opening the HTML directly or using Live Server will not provide the Python API.

## Deploy on Vercel

Use this folder (the one containing `vercel.json`) as the Vercel project's
Root Directory. The config selects the Other framework preset, builds the three
browser assets into `public/`, and rewrites `/api/*` to the Python function in
`api/index.py`. No third-party Python packages or separate backend URL are needed.
The frontend uses same-origin API requests, including on preview deployments.

Commit and push the changed files, including `api/`, `scripts/` and `vercel.json`,
then redeploy. After deployment, open `/api/state` on your Vercel domain: it
should return JSON containing `catalogue`, `basket` and `version`. Then open the
home page and try adding a fish to the basket. Check the function logs in Vercel
if `/api/state` fails.

On Vercel this is a **temporary demo**: the function writes a fresh synthetic
database under `/tmp`, because the deployed source directory is read-only.
It does not copy local customer records into that database. State can disappear
when an instance restarts and is not shared between instances, so sessions,
baskets, orders and stock are not reliable across instances or redeployments.
A lock serializes requests within one instance only. A real hosted shop needs a
shared database with transactions before relying on saved orders or stock.
Local runs continue using this folder's `customer_data.txt`.

Only HTML, CSS and JavaScript are copied to the public deployment directory;
the customer text database and Python source are not published as static assets.

Deployment regression checks (from this folder):

```text
python -m unittest discover -s tests -v
```

## Customer journey

1. Explore a catalogue of twelve demo species with prices, stock and range profiles.
2. Save tank-volume, temperature, pH, zone and per-fish price requirements.
3. Search by species (partial names supported) or `#ID`, and sort the results.
4. Open a fish profile or explore BFS/DFS condition matches and a group shortlist.
5. Add fish to a basket, change quantities and browse its previous/next links.
6. Review the estimated total and the conditions shared by the whole selection.
7. Enter a name and contact number to submit a demo order request.
8. Reopen My requests and follow the repeating care checklist.

The catalogue uses fictional demo prices in AED and sample fish conditions. The
drawn fish are illustrations. No payment is collected, no delivery is booked and
no request is sent to a real shop. A submitted request reserves demo stock and
stays at **Request received**; this version has no shop-side fulfilment workflow.
The catalogue is read-only for customers. There are no stock-edit or sale buttons.

## Data structures and CLO coverage

| CLO | Actual implementation | Where to demonstrate it |
|---|---|---|
| CLO1 | Catalogue arrays, linked basket, circular care list and price tree with different access patterns | Explain each structure's purpose in CLO Lab |
| CLO2 | Comparison counters, complexity analysis and validation algorithms | Run CLO Lab's comparison, or explain the order algorithm below |
| CLO3 | Linear/binary search and bubble/insertion sort | Catalogue search/sort and the controlled comparison |
| CLO4 | Doubly linked basket and circular care list | Basket previous/next navigation and saved care progression |
| CLO5 | Price BST insertion/range search, plus adjacency-list graph with BFS/DFS | Live tree in CLO Lab and graph in Matchmaker |

All core structures and algorithms are implemented in `dsa.py`, rather than only
described. Python `dict`/`set` provide lookup and visited-state bookkeeping. BFS
uses a deque as its queue; DFS uses recursion. The browser renders API results.

**Price BST:** each node contains one integer-cent price and all fish at that
price. Catalogue records are inserted into the tree, and budget queries prune
branches outside the inclusive price interval. This tree serves budget filtering;
binary search serves an exact fish-ID lookup.

**Graph:** eligible fish must be in stock, within the per-fish budget and overlap
every selected range. An edge requires shared tank, temperature and pH values
within the customer's ranges, plus the same swimming zone. This preserves the
project's shared-zone rule; it is not a biological assertion about other zones.
Direct matches and indirect connections are distinguished. BFS or DFS visit order
drives a greedy shortlist that maintains a group-wide intersection of all three
numeric ranges and a zone. Reachability alone does not qualify a whole group, and
the shortlist is not a maximum compatible group.

**Basket:** records contain fish ID and quantity. A doubly linked list performs
find, append and remove operations; its actual previous/next IDs drive browsing
and appear in CLO Lab. The basket is reconstructed from its saved records for an
operation and serialized afterward.

**Care:** the last node points to the first. Completing a task follows `next`,
wraps the index and increments a completed-cycle count. Progress persists. This
is an untimed checklist, not a reminder service or prescribed care schedule.

**Comparison:** both searches use the same ID and the complete twelve-record
catalogue; both sorts use the same selected column and identical copies. Binary
search's insertion-sort preparation is counted separately. Counts measure logical
key comparisons rather than wall-clock execution time.

## Complexity

Let n be catalogue records, b basket entries, o saved orders, V eligible graph
vertices, E edges, h BST height and k returned price matches. Text fields have
bounded lengths and the number of zones/factors is fixed.

| Operation | Time | Extra space |
|---|---|---|
| Linear search returning all matches | O(n) | O(k) results |
| Binary search after preparation | O(log n) worst, O(1) best | O(1) |
| Bubble sort with early exit | O(n²) worst, O(n) best | O(1) |
| Insertion sort | O(n²) worst, O(n) best | O(1) |
| BST insertion | O(h), worst O(n) | O(1) per inserted node |
| Build unbalanced BST | O(nh), worst O(n²) | O(n) |
| Budget range query | O(h + k), worst O(n) | O(h + k) |
| Graph construction | O(n + V²) | O(V + E) |
| BFS or DFS | O(V + E) | O(V) |
| Group selection after traversal | O(n + V) | O(n + V) |
| Append a known linked-list node | O(1) | O(1) |
| Locate/update/remove a basket record | O(b) | O(1) excluding reconstruction |
| Advance an existing circular list | O(1) | O(1) |

Array copies add O(n) space. BST construction and ID-order preparation are not
free. Rebuilding structures and reading/writing the shared text file add work
proportional to stored data, including other local customer sessions. Recursive
tree traversal can use O(n) stack space in a degenerate tree. The live price tree
is unbalanced, so logarithmic lookup is not guaranteed.

## Order-request algorithm

```text
Load the separate customer file and find this customer's session
Reject a stale version, an empty basket or missing contact details
For each basket entry:
    Find its catalogue record and verify stock is sufficient
    Calculate the line total from the server's integer-cent unit price
After every entry passes validation:
    Reserve the requested quantities
    Append an order snapshot to a doubly linked history
    Empty this customer's basket and increment its version
Atomically replace customer_data.txt with the entire updated state
Return only this customer's updated snapshot
```

The stock-check and price-lookup loops cost O(bn), and constructing/appending the
history costs O(o). File persistence adds the size of all saved data. Failed
validation or a failed write preserves the previous file, basket and stock.
The local HTTP server handles requests sequentially, so two requests cannot
reserve the same remaining stock simultaneously. Version checks reject duplicate
submissions and stale-tab changes. A basket does not reserve stock before submission.

## Persistence and customer separation

`customer_data.txt` lives only inside this folder. It contains the independent
catalogue, demo stock, requirements, baskets, requests and care progress.
The app writes to a temporary file, flushes it and replaces the database atomically.
Corrupt files are reported and preserved instead of silently reset.

A random HttpOnly, SameSite cookie identifies a local customer session. Responses
contain the public catalogue and only that customer's basket, requests and care
progress. Static routes whitelist HTML/CSS/JS; they never expose the text database.
Clearing the cookie starts a new customer session. This is a local coursework
session model, not account authentication for a production shop. Keep it on
localhost; real deployment would require authentication and production storage.

## Verification

```text
python -m unittest discover -s customer_app -p test_*.py -v
node customer_app/test_frontend.cjs
```

Python tests cover structures, inclusive budget queries, graph intersections,
search/sort correctness, persistent baskets/care/orders, customer separation,
stock conflicts, duplicate submissions, failed writes and the actual HTTP API.
The JavaScript checks run the real frontend against an isolated Python server
using a small DOM. They exercise every screen, order submission, reload, failures
and structure diagrams. They do not assert browser layout or screenshots.
