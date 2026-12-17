# Design System — 社交图谱分析 (Social Graph Analytics)

## Aesthetic Direction
Product-page editorial craft (Apple / Google / Claude register) tailored for live university thesis defense projection and desktop inspection. Replaces the conventional multi-sidebar admin dashboard and hairball force graph with narrative scroll beats, structured multi-perspective network views, and dual-theme high-contrast tokens.

## Dual-Theme Token Architecture (`src/styles/tokens.css`)
- **Dark Theme (`data-theme="dark"`, default)**:
  - Ground `--bg: #000000`, primary tile `--bg-raised: #161617`, secondary surface `--bg-raised-2: #1f1f21`, inset stage `--bg-inset: #0b0b0c`.
  - Hairlines `rgba(255, 255, 255, 0.09)` / `0.16`.
  - Typography `--text: #f5f5f7`, `--text-2: #a1a1a6`, `--text-3: #6e6e73`.
  - Inverted primary CTA pill (`#f5f5f7` fill, `#1d1d1f` ink); interactive accent `--accent: #2997ff`; anomaly danger `--danger: #ff453a`.
- **Light Theme (`data-theme="light"`, classroom projector mode)**:
  - Ground `--bg: #f5f5f7`, primary tile `--bg-raised: #ffffff` with soft ambient elevation (`0 10px 36px rgba(0, 0, 0, 0.06)`), inset `--bg-inset: #ececf0`.
  - Typography `--text: #1d1d1f`, `--text-2: #6e6e73`, `--text-3: #8e8e93`.
  - Inverted primary CTA pill (`#1d1d1f` fill, `#f5f5f7` ink); interactive accent `--accent: #0071e3`; anomaly danger `--danger: #e3302a`.
- **Data Palette**:
  - 8 vivid department tokens (`--dept-1` .. `--dept-8`) reserved strictly for community data encoding.
  - Red spectrum (`--anom-spammer`, `--anom-clique`, `--anom-bot`) reserved strictly for anomalous accounts and alerts, paired with distinct geometric fingerprints (`AnomalyGlyph.vue`).

## Typography & Scale
- Self-hosted variable font **`MiSans VF`** (`misans`), single-family hierarchy with tight headline tracking (`-0.025em`) and `tabular-nums` (`.num`) across all metrics, scores, degrees, and millisecond latencies.
- Projector-safe fixed scale: Display `72px` (`52px` below `1100px`), H1 `48px`, H2 `32px`, H3 `22px`, Body `17px`, Small `15px`, Caption `13px`.

## Surfaces & Navigation
- Fixed `56px` translucent top navigation bar (`AppNav.vue`) with 5 primary destinations (`总览` · `社交圈` · `关系查询` · `异常检测` · `数据管理`), live Neo4j status indicator, preset dataset switcher, and instant Dark/Light theme toggle.
- Single tile container primitive (`.tile`, `28px` radius, no nested card-in-card borders).

## Multi-View Graph Representations
1. **Department-Clustered Constellation (`NetworkConstellation.vue`)**: Anchor-guided force layout separating communities around an ellipse while letting unanchored anomalies drift between clusters.
2. **Structural Fingerprint Cards (`FingerprintTiles.vue` & `AnomalyGlyph.vue`)**: Starburst (`spammer`), dense complete subgraph (`clique`), and cross-community jumper (`random_bot`).
3. **Community Chord Diagram (`DepartmentChord.vue`)**: Cross-department attention flows.
4. **Degree × Clustering Scatter (`DegreeScatter.vue`)**: Corner separation of anomaly classes in structural feature space.
5. **Concentric Ego Rings (`EgoRings.vue`) & Range-Bar Dossier (`PersonDossier.vue`)**: 1-hop and 2-hop social circles sectored by department, solid mutual vs dashed one-way links, and p10–p90 normal range bars.
6. **Horizontal Person-Card Path Chain (`PathChain.vue`) & N-Hop Reach Waterfall (`HopWaterfall.vue`)**: Step-by-step shortest path cards and six-degrees reach breakdown.
