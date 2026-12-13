# VisuReach research and architecture

[Back to the guide](../README.md) · [中文](RESEARCH_zh.md)

These measurements apply to the CP04 research build under the reported test conditions.

## How it works

```mermaid
flowchart LR
    V[Local video] --> I[Evidence catalog]
    I --> A[Agent selects a region or time range]
    A --> F[Retrieve original frames or resample]
    F --> E[Compare and record evidence]
    E --> Q{More evidence needed?}
    Q -->|Yes| A
    Q -->|No| R[Grounded observation]
```

This is a conceptual workflow, not a screenshot or recorded demonstration.

- **Search before inspecting:** navigate candidate frames, temporal cues and unobserved intervals instead of opening every frame.
- **Revisit the source:** retrieve native-resolution frames by source PTS, compare crops and request local resampling.
- **Trace evidence:** keep original images, derived images, measurements and text sources distinct; retain uncertainty and revise observations.
- **Extend when needed:** optional OCR, ASR and semantic retrieval; adaptive refinement is available in separate research configurations.

## Benchmark

**BM02 Preview 02** evaluates three complete observation products on seven frozen tasks, with four video sources and 63 formal observations.

**Comparison baselines.** [dsh-video-storyboard](https://github.com/SAOS-3624/dsh-video-storyboard) (P1, v0.8.3) is a native DSH plugin for scene-aware storyboard compression and targeted zoom; [watch-skill](https://github.com/oxbshw/watch-skill) (P2, v1.4.3) provides persistent video indexing, evidence retrieval and reinspection via MCP. Both support autonomous tool selection and follow-up observation, offer complementary approaches, and continue the frozen BM01 comparisons. P1 uses its default configuration; P2 uses the native MCP engine with 16 of 39 tools exposed under the recorded-video-only isolation policy, not the complete DeepWatch workspace. [Comparison products, selection rationale and fairness boundaries](https://github.com/AporiFell/EvidenWeft-Archive/blob/main/BASELINES.md).

| System | Mean supported fact coverage | Semantic CZ | CZ + zero observed tool errors | Proxy cost (CNY) |
| --- | ---: | ---: | ---: | ---: |
| VisuReach CP04 | 100.0% | 21/21 | 19/21 | ¥8.5630 |
| [Storyboard](https://github.com/SAOS-3624/dsh-video-storyboard) | 98.8% | 20/21 | 13/21 | ¥8.4690 |
| [Watch-skill](https://github.com/oxbshw/watch-skill) | 82.1% | 11/21 | 11/21 | ¥5.8563 |

![BM02 product Pareto frontiers](https://raw.githubusercontent.com/AporiFell/EvidenWeft-Archive/e78cdabf09af45101ff4cc1f4b5b4337db8edf12/bm02/benchmark/pareto_product.svg)

Each product has 21 runs. CZ is the full recorded fact-coverage condition without counted semantic errors or unresolved claims; the extra tool-error filter is separate. The benchmark compares complete research systems, not standalone algorithms. CP04 is **not** the v0.6.0 stable release. Only one source is short real footage; the preview covers 63 of 117 planned runs. No general accuracy or overall superiority claim is made.

[Full benchmark, methodology, limitations and reproduction](https://github.com/AporiFell/EvidenWeft-Archive/blob/e78cdabf09af45101ff4cc1f4b5b4337db8edf12/bm02/benchmark/BENCHMARK.md) · [Machine-readable diagnostics](https://github.com/AporiFell/EvidenWeft-Archive/blob/e78cdabf09af45101ff4cc1f4b5b4337db8edf12/bm02/benchmark/PARETO_DIAGNOSTICS.json)

**Cost interpretation:** The primary economic metric is estimated proxy cost (CNY), calculated from recorded token classes using the same frozen unit prices and exchange rate for all runs. [DeepSeek uses peak/off-peak API pricing](https://api-docs.deepseek.com/quick_start/pricing/); actual charges may vary by billing period, pricing policy and account route. These amounts are relative reference values only, not verified bills or current price quotes. [Supplementary token breakdown and token-based fronts](https://github.com/AporiFell/EvidenWeft-Archive/blob/main/TOKEN_USAGE.md).

**Timing and reproducibility:** Non-tool elapsed times (including model wait and total wall time) are reference-only due to network fluctuations and other provider/host effects. Tool time is measured separately but depends on workload and hardware. Performance and Pareto fronts describe relative results under the recorded conditions; neither absolute values nor relative ordering are guaranteed to transfer. Model-side and hardware-side reproducibility are not guaranteed; algorithm/tool replay is supported only within documented controlled cases. [Full reproducibility policy](https://github.com/AporiFell/EvidenWeft-Archive/blob/main/REPRODUCIBILITY.md).

## Architecture

| Repository | Responsibility |
| --- | --- |
| **VisuReach** | Installable plugin, MCP tools, observation session and evidence delivery |
| [EvidenWeft](https://github.com/AporiFell/EvidenWeft) | Video evidence nomination, catalog construction and source-grounded comparison |
| [PrediLoom](https://github.com/AporiFell/PrediLoom) | Finite-budget predicate querying and candidate identification research |
| [EvidenWeft-Archive](https://github.com/AporiFell/EvidenWeft-Archive) | Frozen experiments, evaluation protocols, reproducibility tooling and historical results |

The CP04 research system integrates the three software repositories at pinned versions; the stable plugin has its own vendored runtime. See the [architecture and evidence contracts](../video_observer_offline060/docs/DETAIL.md).

## Project status and development

- Stable installable source: [video_observer_offline060/](../video_observer_offline060/).
- Integrated research: refer to the version locks in the [BM02 report](https://github.com/AporiFell/EvidenWeft-Archive/blob/e78cdabf09af45101ff4cc1f4b5b4337db8edf12/bm02/benchmark/BENCHMARK.md); research snapshots are not release endorsements.
- Current priorities: engineering reliability, efficient evidence acquisition and clear, reproducible cross-model evaluation.
- Historical experiments and failures: [Archive index](https://github.com/AporiFell/EvidenWeft-Archive/blob/main/INDEX.md).

Report installation problems or reproducible evidence failures in [Issues](https://github.com/AporiFell/dsh-visureach/issues), including the version, host, platform and sanitized reproduction steps. Do not publish private video frames or credentials.

## License and citation

[Apache License 2.0](../LICENSE). When citing results, identify the exact product version and frozen benchmark report, not merely the default branch.

[VisuReach](https://github.com/AporiFell/dsh-visureach) · [EvidenWeft](https://github.com/AporiFell/EvidenWeft) · [PrediLoom](https://github.com/AporiFell/PrediLoom) · [Research archive](https://github.com/AporiFell/EvidenWeft-Archive)

[Integrated release status](../RELEASE_READINESS.md) · [Brand assets](../assets/brand/)
