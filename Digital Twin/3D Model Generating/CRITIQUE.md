# Critique: Urban 3D Pipeline Architecture (v1.0, 19 Dec 2026)

Reviewed file: [urban_3d_pipeline_architecture.md](urban_3d_pipeline_architecture.md)

## Verdict

The direction is right. These parts are sound: one pipeline with separate visual and geometric outputs, the block as the processing unit, immutable raw data, full provenance logging, a license register from day one, and a decision gate at the end of each phase.

The main weaknesses:

1. Georeferencing comes too late: after both models are built, not at the camera poses.
2. The schedule is waterfall. The first end-to-end result arrives in month 5.
3. The hardest input, phone video at block scale, comes first, but the plan has none of the capture controls it needs.
4. No step turns a mesh into buildings, yet the GIS, BIM and twin goals all depend on it.
5. Several license entries are wrong or missing.

---

## 1. Major issues

### 1.1 Georeference once, at the camera poses, not after the models

Layer 6 and section 5 georeference the visual and geometric models after they are built, then require that both use "the same parameters". There is a simpler and safer order:

1. Align the SfM result (camera poses + sparse points) to the control points once, with a similarity transform. COLMAP's `model_aligner` does this.
2. Run MVS and splat training from the aligned poses.

Both models then inherit one transform by construction, so nothing needs reconciling afterwards.

Also, store projected coordinates as **offset + local frame**, for example a project origin plus local ENU. Splat trainers and many mesh tools use float32. At a UTM northing of ~3–4 million m, float32 rounds to steps of ~0.25 m. That is coarser than the accuracy you are trying to deliver.

### 1.2 Phone video at block scale is the hardest path, not the easy start

The doc does not address these problems:

- rolling shutter and motion blur;
- auto exposure and white balance that change from frame to frame;
- electronic or optical stabilization, which changes the intrinsics every frame;
- lens switching on multi-camera phones;
- drift over long street sequences, and no scale;
- phone GNSS errors of several to tens of meters in street canyons.

Fix this in the capture protocol, and write that protocol **before** the engine tests, not in phase 2:

- Lock exposure, focus and white balance. Turn stabilization off. Use one fixed lens. Use a short shutter, or timed stills instead of video.
- Walk **closed loops** around the block so SfM can close the loop and correct drift.
- In every block, include scale bars or measured distances, plus surveyed GCPs, with some kept back as independent checkpoints.
- Consider phones with LiDAR or AR pose output (ARKit/ARCore) as a pose prior.

The decision was "mobile first" and that can stay. But think about running a small drone test in parallel instead of waiting until month 3–4. One oblique drone flight with RTK/GCP gives a georeferenced envelope of the block and its roofs, using mature tools (ODM). Ground capture then fills in the facades and registers to that envelope. Georeferencing for the whole system should not depend on the phone path alone.

### 1.3 Waterfall schedule: the first end-to-end result arrives too late

Geometry and georeferencing come in weeks 13–16, the viewer in 17–20 and the pilot in 21–24. Integration risks (format conversions, coordinate frames, browser support for splats) will only show up in months 5–6.

**Build a walking skeleton by about week 6.** Capture one small block, process it with plain COLMAP and one splat trainer, georeference it with a few GCPs and show it in the browser. Script all of it, with no portal. After that, each phase improves one stage of a pipeline that already runs end to end.

The ordering also has a circular dependency. Phase 1 (engine tests) needs data, but the capture protocol is phase 2, so the engines would be judged on uncontrolled data. Merge the two phases or swap them.

### 1.4 Nothing turns a mesh into buildings

The viewer must let users "select a building and link it to GIS". Urban Model manages "buildings", and Urban Twin links BIM. Yet the pipeline only produces an unstructured mesh, point cloud and splat. These pieces are missing:

- **Per-building segmentation**: for example, clip using footprints from PostGIS (cadastre), or classify the point cloud.
- **Building IDs** carried into the 3D Tiles feature metadata, with a defined metadata schema.
- **A semantic target model**, CityGML or CityJSON at LOD1/LOD2. GIS can use it, and it is the bridge to the `BIM/` and `CIM/` folders in this repo.

Add this as its own layer between geometric modeling (5) and georeferencing/GIS (6).

### 1.5 License table: wrong or missing entries

| Item | Problem |
|---|---|
| OpenMVS | Listed as the alternative to COLMAP MVS but missing from the license table. It is **AGPL-3.0**. |
| OpenDroneMap | Not just "needs review": it is **AGPL-3.0**. |
| MinIO | **AGPL-3.0**. Its community edition also went into maintenance mode in late 2025; check its status now before choosing it. For the MVP, local disk or a NAS is enough. Later, consider SeaweedFS (Apache-2.0). |
| "FeedForward" | Not a product name. Name the actual models (VGGT, MASt3R, …), each with its own code license and weights license. |
| LingBot-Map, LoopMap | Confirm the repository, the code license, the **weights** license and their real capabilities. I could not verify these from my own knowledge. |

General points:

- **Model weights have their own licenses, separate from the code.** For example, SuperPoint's weights are non-commercial even where the wrapper code is permissive. For learned matching, pick something like ALIKED/DISK + LightGlue.
- **What GPL or AGPL means for you depends on how you deliver.**
  - Running a GPL tool as a separate process inside your own service is generally fine.
  - AGPL applies if you modify the tool and users reach it over a network.
  - Both apply in full if you ship the software to a client to run on their own premises.

  Decide the delivery model (SaaS or on-premises) early, because it decides which tools are acceptable. Have a lawyer check the result.

### 1.6 Hardware: one 16 GB GPU shared by five people

- **16 GB of VRAM** means block-scale splat training and MVS need **tiling from day one**. In the doc it appears only as a risk mitigation.
- **The RTX 5080 is a Blackwell card (sm_120).** It needs CUDA 12.8+ and a recent PyTorch build. Many research repos with custom CUDA extensions will not build on it as they are. Give week 1 to building each candidate tool on this card **before** choosing it.
- **One GPU means a queue.** The orchestrator needs a GPU concurrency limit of 1. If pilot throughput matters, plan for a second GPU or cloud time, and its cost.

---

## 2. Important gaps

- **Privacy and permits.** Street video captures faces and license plates. Blur them before data leaves raw storage and before splat training, or the published splats will show them. Drone flights over a city need permits, so put the permit lead time in the schedule. A drone start in month 3–4 may be unrealistic.
- **Versioning in the folder layout.** Section 4 says each stage has independent versions, but the layout has no place for a run or version: `03_reconstruction/colmap/` holds only one result. Use `runs/<run_id>/` with a manifest that records input hashes, tool versions, parameters, the CRS and the origin offset. The city → region → block hierarchy from section 7 is also missing from the layout. If one project is one block, say so.
- **Splats in 3D Tiles.** The doc treats publishing splats as a separate, unsolved problem. During 2025, Cesium added Gaussian splat support to 3D Tiles through a glTF extension, including SPZ compression. Check its current status: one 3D Tiles path might serve both outputs.
- **Undefined QA metrics.** "Visual coverage of at least 90%" does not say of what, or how it is measured. Suggested definitions:
  - **Geometry:** RMSE on independent checkpoints, per accuracy class.
  - **Visual:** PSNR / SSIM / LPIPS on held-out frames.
  - **Coverage:** the percentage of facade length (from the footprints) that the model covers.

  Define the accuracy classes in phase 1. Otherwise the phase 4 gate ("expected accuracy") cannot be judged.
- **Cost per block.** The phase 6 gate needs data. Start logging capture hours, GPU hours and operator hours per block from week 1.
- **Too heavy for an MVP.** FastAPI + Prefect + MinIO + PostgreSQL + a portal is a lot for one workstation. The phase 3 gate (processing without an operator) can be met with a CLI, a config file and a manifest. Add the service layer in phase 5, when the viewer needs it.
- **The AI vs COLMAP test (phase 1 gate) needs a protocol.** Use the same image set and the same checkpoints, and measure time and VRAM. Feed-forward models often limit how many frames fit in one pass on 16 GB.
- **COLMAP settings for video.** Use sequential matching with loop detection. For large sets, try global SfM (GLOMAP), which is much faster than incremental mapping.

---

## 3. Minor and editorial

- The doc opens with «حرف آخرم» and a leftover "request for a proposal" heading, so it reads like pasted chat. Move the closing remarks to the end, and open with purpose, decisions and scope.
- The Mermaid diagram has no LingBot branch, no QA feedback loop (on failure, re-capture or re-process), and puts georeferencing after the models (see 1.1).
- In the team table, nobody owns DevOps or data management. The product lead role is mentioned but is not a team member: is it a sixth person?
- Each decision gate should say what happens if the answer is "no". For example: phase 1 is "no" → drop the AI path and keep COLMAP only.
- Section 15 suggests a separate GitHub repo. This folder can serve that purpose until the project grows.

---

## Suggested next steps

1. Revise the doc on points 1.1–1.4: georeference at the poses, build the walking skeleton, write the capture protocol first, and add the building layer.
2. Fix the license table and decide the delivery model (SaaS or on-premises).
3. Week-1 test: build every candidate tool on the RTX 5080.
