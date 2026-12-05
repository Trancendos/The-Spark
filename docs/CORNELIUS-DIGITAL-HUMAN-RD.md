# Cornelius MacIntyre — Digital Human R&D Blueprint

## Objective
Turn the supplied stylised portrait into a local-first interactive digital human while keeping The Spark's evidence, governance, zero-cost and replaceable-adapter principles.

## Architecture

```mermaid
flowchart LR
  A[Reference portrait] --> B[Identity & provenance]
  B --> C[Image to 3D candidate]
  C --> D[Blender cleanup + Rigify]
  D --> E[VRM/GLB + blendshapes]
  MIC[Microphone] --> STT[whisper.cpp]
  STT --> LLM[Impfy / llama.cpp GGUF]
  LLM --> TTS[Kokoro / authorised OpenVoice]
  TTS --> FACE[Audio2Face-3D / viseme fallback]
  FACE --> E
  E --> WEB[Three.js + three-vrm]
  LLM --> TOOLS[Allowlisted Spark skills]
  GOV[Logic Cores + Tool Governance + AI-BOM] --> B
  GOV --> LLM
  GOV --> TOOLS
```

## Vendor lessons translated into Spark design
- Commercial digital-human products prove that conversation, rendering, animation and cognition should be orchestrated as separate services. The Spark keeps those boundaries but makes each adapter replaceable.
- NVIDIA Audio2Face-3D demonstrates a strong local facial-animation architecture: audio in, blendshape/mesh/joint animation out. Prefer this for GPU deployments; use phoneme/viseme fallback on low-power devices.
- LivePortrait and MuseTalk are valuable 2D/2.5D stepping stones while the 3D mesh/rig is being refined. They should not become the canonical asset.
- TRELLIS-class and SF3D-class models are useful for first-pass geometry, but generated topology must pass mesh, rig and licence gates before becoming an approved avatar.
- VRM provides a practical open humanoid interchange target for web avatars; Three.js/three-vrm provides a zero-cost web runtime.

## Progressive delivery
1. **Interactive 2.5D Cornelius**: source portrait, local STT/LLM/TTS, lip-sync fallback.
2. **Rigged stylised 3D Cornelius**: image-to-3D candidate, Blender cleanup, humanoid rig, visemes/ARKit-like expression set, VRM export.
3. **Embodied Cornelius**: gaze, gestures, idle behaviours, emotional prosody, interruptible streaming speech and spatial interaction.
4. **Agentic Cornelius**: allowlisted Spark skills, evidence-backed actions, observable state and reversible operations.
5. **Adaptive Cornelius**: behaviour policy learns only from validated session outcomes; personality and identity assets remain immutable unless explicitly versioned.

## Required skills matrix
| Skill | Purpose | Gate |
|---|---|---|
| avatar.identity.capture | Reference cleanup, segmentation, provenance | asset hash + source record |
| avatar.geometry.generate | Generate multiple 3D candidates | licence + geometry QA |
| avatar.topology.repair | Retopology, UV, normals, PBR cleanup | Blender validation |
| avatar.rig.humanoid | Skeleton + IK + retargeting | pose regression tests |
| avatar.face.shape_keys | Visemes, expressions, eye/brow controls | facial QA |
| avatar.speech.stt | Local speech-to-text | microphone consent + confidence |
| avatar.speech.tts | Local text-to-speech | voice provenance |
| avatar.face.animate | Audio/phoneme to facial movement | latency + sync score |
| avatar.behaviour.plan | Gaze, gesture, idle, turn-taking | bounded behaviour policy |
| avatar.reason | Local GGUF cognition | Logic Core + tool allowlist |
| avatar.render.web | VRM/GLB browser runtime | performance budget |
| avatar.qa | Mesh, rig, lip-sync, latency, memory and safety tests | release threshold |

## Zero-cost boundary
“Zero cost” is interpreted as zero incremental software/service licence spend. Local GPU/CPU, storage and electricity still have real resource cost. Any component whose model terms are non-commercial, source-available-but-not-OSI, or otherwise restrictive remains quarantined until Tool Governance approves the intended use.
