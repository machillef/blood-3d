# blood-3d

An agent-native 3D scene runtime, glTF/GLB loader, headless/live renderer, and shared **MCP + CLI** core written in [Blood](https://github.com/anomalyco/blood).

> Personal experiment — no support or maintenance commitment; external PRs and issues are disabled.

## Goals

- Deterministic Blood core for 3D scenes, transforms, cameras, lighting, materials, and animation.
- Headless offscreen rendering (PNG/turnaround/validation) alongside interactive live viewport viewing on Linux (Vulkan / `wgpu-native`) and WebGPU where applicable.
- One shared Blood core exposing both **MCP** and **CLI** so humans and coding agents can inspect, edit, light, validate, and render 3D scenes and iterate cleanly with Blender exports.

## Status

Early exploration (Milestone 1).
