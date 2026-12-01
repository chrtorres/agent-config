# Blender GPU use, memory limits and long builds

Rules for heavy Blender work (bakes, subdivided detail copies, path-traced stills) on a desktop that is also running the user's editor. They come from builds that were repeatedly killed, and one test that took the user's editor down with it.

## Check the machine first

Before any heavy build, check memory, swap and GPU:

```bash
free -h; cat /proc/pressure/memory
nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv
systemctl --user status systemd-oomd 2>/dev/null | head -3; command -v systemd-run
```

Record the GPU name and VRAM in the build report, not in shared files.

## Memory: what happens and how to stay safe

- **systemd-oomd kills whole cgroups under memory pressure, and it may pick the wrong one.** A Blender job that pushes pressure up can get the editor's or terminal's scope killed instead. Kills that look like "the session ended" or "the background task stopped" may really be oomd. Check with `journalctl --user --since -30min | grep -i oom`.
- **Run every heavy job, including quick tests, under a hard cap** with [run_capped.py](../scripts/run_capped.py). It starts the job as a transient `systemd-run --user` unit with `MemoryMax` and `MemorySwapMax`, so an overflow kills only that job. The unit also survives the calling shell exiting. Choose a cap that leaves room for the desktop: on a 16 GB machine, 9 GB for builds and 4–7 GB for tests. `ManagedOOMPreference=avoid` has no effect on user units. `systemd-run --same-dir` is ignored with `--wait`, so pass absolute paths (the helper does).
- **Log each stage's peak memory** so a killed run shows where it stopped. Print `resource.getrusage(resource.RUSAGE_SELF).ru_maxrss` with a timestamp at each build section (`STEP hh:mm:ss peak N GB name`). Sample `free -m` every 10 s into a log beside it.
- **Subdivision is the usual spike.** Measured on a 76k-vertex body, level 2 (1.83 million vertices), Blender 4.5:

  | Method | Peak memory |
  |---|---:|
  | Subdivision modifier, default quality, `new_from_object` | 13.1 GB |
  | Same, `modifier_apply` | 13.6 GB |
  | Same, other objects hidden | 13.2 GB |
  | Same, vertex groups removed | 13.5 GB |
  | **Subdivision modifier `quality = 1`** | **3.9 GB** |

  `quality = 1` gives the same vertex count and was fine for baking normal detail. It applies to quick Workbench previews as well: a level-1 preview modifier at default quality was killed by systemd-oomd under a 9 GB cap, and it ran at 0.4 GB with `quality = 1`. With it, the full build peaked at 5.8 GB instead of 12.4 GB and finished in about 4 minutes.
- **Clearing swap** (`sudo swapoff -a && sudo swapon -a`) only helps between jobs. During a build it competes for RAM and can trigger the very kill it was meant to avoid. It looks like it hangs until swap is empty; that is normal.
- Free the high-resolution copy as soon as its bake is saved, and keep heavy arrays (neighbourhood tables, KD-trees) to the vertices you are editing.

## GPU rendering and baking

- Pick the device at run time, trying OptiX, then CUDA, then the CPU, and record which one ran:

  ```python
  prefs = bpy.context.preferences.addons["cycles"].preferences
  device = "CPU"
  for kind in ("OPTIX", "CUDA"):
      try:
          prefs.compute_device_type = kind; prefs.get_devices()
          gpus = [d for d in prefs.devices if d.type == kind]
          if gpus:
              for d in prefs.devices: d.use = d.type == kind
              scene.cycles.device = "GPU"; device = f"{kind} {gpus[0].name}"; break
      except Exception:
          pass
  ```

- Bake on the GPU at low sample counts: colour and roughness through an Emission bake at about 8 samples, normal at about 8, ambient occlusion at about 64, and the selected-to-active muscle normal at about 4. Bake 4096 px maps into a full-body UV atlas. If no existing UV layer covers the whole body, make one with Smart UV Project first.
- Path-traced stills: about 96 samples with denoising, the AgX view transform, soft area lights and an 85 mm camera with depth of field. An 8 GB card handled 4096 px bakes and 1080–1440 px stills. The memory limit was system RAM, not VRAM.
- The browser cannot do true subsurface scattering, so approximate the soft falloff with sheen and a light clearcoat. Say so in the README.

## Long builds and sessions

- Launch builds detached (run_capped without `--wait`, named with `--unit`). Wait for them with a background loop that ends when a done-marker appears or the unit stops. Do not poll in the foreground.
- Have the build write a done-marker with its exit code, then render close-ups as a second step.
- Copy the built GLB into `review/model.glb` only after the build reports success. Copying an older GLB gives a review that does not match the report.
