# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- Primary: the thesis defense committee (计算机学院答辩组老师), watching the system projected on a large screen from several meters away while the student drives it live. They are category-fluent computer science faculty with a few minutes per student; they judge whether the system is complete, correct, and understandable.
- Secondary: the student author (毕设作者) operating the demo, and reviewers opening the system on their own machines or seeing screenshots in the thesis and defense slides.

## Product Purpose

A web system for managing and analyzing a social network stored as a graph: import user/relationship data into Neo4j, run CRUD and relationship queries (friends, common friends, shortest path, N-hop neighbors), visualize the network, extract structural features (degree, in/out ratio, clustering coefficient, PageRank, average neighbor degree, reciprocity), and detect anomalous accounts with statistical (Z-Score, LOF) and machine-learning (Isolation Forest, spectral embedding + IF) methods, evaluated by Precision/Recall/F1/AUC on data with injected anomalies.

Success: within the first minute the committee understands what the network looks like, how many communities it has, and where the anomalous accounts hide; every task-book requirement is findable in seconds; the demo never stalls or errors.

## Positioning

Not a generic admin dashboard: the system makes the network's structure legible. Three anomaly types (spammer 刷粉营销号, clique 水军互关团伙, random bot 跨社群随机机器号) each leave a distinct, visible structural fingerprint, and the interface shows that fingerprint instead of an unreadable hairball.

## Operating Context

- Live defense demo on a projector (light conditions of a lecture room, low projector contrast, viewers far away).
- Screenshots exported into the thesis (Chapters 5–6) and defense slides.
- Backend: FastAPI + Neo4j 5 at 127.0.0.1:8000; API contract in `docs/api_contract.md`.

## Capabilities and Constraints

- Stack fixed: Vue 3 + Vite + TypeScript, Element Plus available, Cytoscape.js and ECharts installed.
- Datasets: `campus_social` (318 users, 6 departments, 18 injected anomalies), `campus_social_clean` (300 users), `snap_facebook` (1,050 users, 50 anomalies).
- Required views (confirmed by the user): ego-centric social circle view (center user, ring 1 friends, ring 2 friends-of-friends, sectors by department); community relationship overview between the 6 departments (chord / sankey); adjacency matrix heatmap ordered by community (clique = solid block, spammer = full row streak); feature scatter plot (degree × clustering coefficient, anomaly types in distinct corners); shortest path as a horizontal chain of person cards; a tidied network graph clustered by community with labels only on key nodes.
- All task-book functions must remain: CSV import, preset loading, user/edge CRUD, four relationship queries with timing, feature extraction, anomaly injection, multi-algorithm comparison, Top-K ranking, highlight-in-graph.

## Evidence on Hand

- Real experiment results in `docs/experiments/` (algorithm comparison, feature ablation, Neo4j vs SQL multi-hop latency).
- Synthetic but realistic Chinese campus user data in `data/presets/`; SNAP ego-Facebook topology sample.

## Product Principles

1. Legibility over completeness: every view answers one question a teacher would ask.
2. Show the fingerprint: anomalies are explained by structure the viewer can see, not only by a score.
3. Readable from the back row: sizes, contrast, and density tuned for projection.
4. Every requirement one click away; nothing hidden behind a modal maze.
5. The demo never breaks: empty, loading, and error states guide the operator.
