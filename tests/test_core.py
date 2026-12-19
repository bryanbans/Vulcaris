"""Comprehensive unit and integration tests for Vulcaris."""

from __future__ import annotations

import hashlib
import io
import json
import struct
import tarfile
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import zipfile
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import Mock, patch

from vulcaris.bench import build_redacted_diagnostics, run_benchmark
from vulcaris.calibrate import calibrate_model
from vulcaris.downloader import DownloadManager, check_disk_space, download_file, model_artifacts, verify_sha256
from vulcaris.engine import BenchEngine, is_oom_log
from vulcaris.eval_coding import extract_python_file, run_coding_eval
from vulcaris.finder import query_hardware_finder
from vulcaris.gguf import GGUF_MAGIC, inspect_gguf
from vulcaris.hardware import GPUDevice, HardwareProfile, _detect_gpus, _linux_gpus
from vulcaris.hardware_bench import _PlacementBenchmarkEngine, _probe_prompt
from vulcaris.manifest import load_manifest, recommend_for_hardware
from vulcaris.models import get_model, load_catalog, model_from_gguf
from vulcaris.planner import plan_automatic, plan_execution
from vulcaris.profiles import LaunchProfile, save_profile
from vulcaris.server import create_server
from vulcaris.setup_engine import _extract_archive, bootstrap_llama_server, select_release_asset
from vulcaris.storage import BenchConfig


def _mock_hw(vram: float, ram_avail: float, disk_free: float = 200.0) -> HardwareProfile:
    gpus = [GPUDevice(0, "Test RTX GPU", vram, max(0.0, vram - 0.5), "cuda")] if vram > 0 else []
    return HardwareProfile(
        os_name="Windows 11",
        cpu_name="Test CPU",
        cpu_cores=8,
        ram_total_gb=ram_avail + 4.0,
        ram_available_gb=ram_avail,
        gpu_name="Test RTX GPU" if vram > 0 else "CPU",
        gpu_vram_gb=vram,
        gpu_backend="cuda" if vram > 0 else "cpu",
        disk_free_gb=disk_free,
        disk_path="C:\\",
        llama_server_path=None,
        gpus=gpus,
    )


def _write_synthetic_gguf(path: Path, moe: bool = False) -> None:
    def _s(val: str) -> bytes:
        b = val.encode("utf-8")
        return struct.pack("<Q", len(b)) + b

    kvs = [
        (_s("general.architecture"), 8, _s("qwen2")),
        (_s("general.name"), 8, _s("Synthetic Qwen Test")),
        (_s("general.file_type"), 4, struct.pack("<I", 15)),  # Q4_K_M
        (_s("qwen2.block_count"), 4, struct.pack("<I", 36)),
        (_s("qwen2.context_length"), 4, struct.pack("<I", 32768)),
        (_s("qwen2.embedding_length"), 4, struct.pack("<I", 3584)),
        (_s("qwen2.attention.head_count"), 4, struct.pack("<I", 28)),
        (_s("qwen2.attention.head_count_kv"), 4, struct.pack("<I", 4)),
    ]
    tensors = []
    if moe:
        kvs.extend(
            (_s(f"qwen2.{name}"), 4, struct.pack("<I", value))
            for name, value in (
                ("expert_count", 8), ("attention.key_length", 256), ("attention.value_length", 256),
            )
        )
        tensors = [
            ("token_embd.weight", 0),
            ("blk.0.ffn_gate_exps.weight", 64),
            ("blk.1.ffn_gate_exps.weight", 192),
            ("blk.1.ffn_gate_shexp.weight", 448),
        ]
    buf = bytearray()
    buf.extend(GGUF_MAGIC)
    buf.extend(struct.pack("<IQQ", 3, len(tensors) if moe else 128, len(kvs)))
    for k, vtype, vbytes in kvs:
        buf.extend(k)
        buf.extend(struct.pack("<I", vtype))
        buf.extend(vbytes)
    if tensors:
        for name, offset in tensors:
            buf.extend(_s(name))
            buf.extend(struct.pack("<IQIQ", 1, 1, 0, offset))
        buf.extend(bytes(-len(buf) % 32 + 512))
    path.write_bytes(bytes(buf))


class TestManifestGGUFAndPlanner(unittest.TestCase):
    def test_single_source_of_truth_catalog(self) -> None:
        raw = load_manifest()
        catalog = load_catalog()
        self.assertEqual([m["id"] for m in raw["models"]], [m.id for m in catalog])

    def test_parse_synthetic_gguf_with_gqa(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fp = Path(td) / "synthetic-qwen-q4_k_m.gguf"
            _write_synthetic_gguf(fp)
            info = inspect_gguf(fp)
            self.assertEqual(info.version, 3)
            self.assertEqual(info.layers, 36)
            self.assertEqual(info.head_count, 28)
            self.assertEqual(info.head_count_kv, 4)
            spec = model_from_gguf(info)
            plan = plan_execution(spec, _mock_hw(vram=16.0, ram_avail=32.0), context_length=16384, kv_quant="q8_0")
            self.assertEqual(plan.tier_mode, "gpu_only")

    def test_moe_uses_routed_tensor_sizes_on_constrained_cards(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "uneven-moe.gguf"
            _write_synthetic_gguf(path, moe=True)
            info = inspect_gguf(path)
        self.assertEqual(info.input_embedding_bytes, 64)
        self.assertEqual(info.routed_expert_bytes, (128, 256) + (0,) * 34)

        gib = 1024**3
        model = replace(
            model_from_gguf(info), size_gb=17, layers=4,
            routed_expert_bytes=(2 * gib, 4 * gib, 5 * gib, 5 * gib),
        )
        plan8 = plan_execution(model, _mock_hw(vram=8, ram_avail=32))
        plan12 = plan_execution(model, _mock_hw(vram=12, ram_avail=32))
        self.assertEqual(plan8.moe_offload_pattern, r"blk\.(1|2|3)\.ffn_.*_exps\.=CPU")
        self.assertEqual(plan12.moe_offload_pattern, r"blk\.(2|3)\.ffn_.*_exps\.=CPU")
        self.assertGreater(
            plan8.kv_cache_gb,
            plan_execution(
                replace(model, attention_key_length=None, attention_value_length=None),
                _mock_hw(vram=8, ram_avail=32),
            ).kv_cache_gb,
        )
        self.assertLessEqual(plan8.vram_allocated_gb, 6.8)
        self.assertLessEqual(plan12.vram_allocated_gb, 10.8)

    def test_moe_skips_oversized_leading_block_and_respects_reserve(self):
        gib = 1024**3
        model = replace(get_model("qwen3-30b-a3b"), size_gb=11, layers=4,
                        head_count=16, head_count_kv=2, embedding_length=2048,
                        input_embedding_bytes=gib // 4,
                        routed_expert_bytes=(5*gib, 2*gib, 2*gib, gib))
        hw = _mock_hw(8, 16)
        plan = plan_execution(model, hw)
        self.assertEqual(plan.moe_offload_pattern, r"blk\.(0)\.ffn_.*_exps\.=CPU")
        reserved = plan_execution(model, hw, reserve_gb=2)
        self.assertLessEqual(reserved.vram_allocated_gb, 4.7)
        self.assertGreater(reserved.ram_allocated_gb, plan.ram_allocated_gb)

    def test_vulkan_cache_and_unsupported_geometry(self):
        model = get_model("qwen2.5-coder-3b")
        hw = replace(_mock_hw(6, 12), gpu_backend="vulkan")
        self.assertEqual(plan_automatic(model, hw).kv_quant, "q8_0")
        for precision in ("q8_0", "q4_0"):
            plan = plan_execution(model, hw, kv_quant=precision)
            self.assertTrue(plan.flash_attn)
            self.assertEqual(plan.llama_server_args.count(precision), 2)
        fallback = plan_automatic(replace(model, attention_value_length=96), hw)
        self.assertFalse(fallback.flash_attn)
        self.assertEqual(fallback.kv_quant, "f16")

    def test_vulkan_preset_start_failure_retries_fp16(self):
        hw = replace(_mock_hw(6, 12), gpu_backend="vulkan")
        model = get_model("qwen2.5-coder-3b")
        with tempfile.TemporaryDirectory() as td:
            engine = BenchEngine(hardware=hw, config=BenchConfig(models_dir=td))
            proc = Mock()
            proc.poll.return_value = 1
            engine.state.process = proc
            engine.state.active_plan = plan_execution(model, hw)
            ctx = dict(model_id=model.id, gguf_path=None, mmproj_path=None, context_length=8192,
                       reserve_gb=0, automatic=True, requested_kv_quant=None, oom=threading.Event())
            with patch.object(engine, "launch") as launch:
                engine._poll_readiness(proc, "", ctx)
                launch.assert_called_once()
                self.assertEqual(launch.call_args.kwargs["kv_quant"], "f16")
        self.assertIn("auto", plan_execution(model, hw, kv_quant="f16").llama_server_args)
        self.assertEqual(plan_execution(model, hw, gpu_layers_override=0).kv_quant, "f16")

    def test_linux_vulkan_shared_heap_and_drm_fallback(self):
        report = """GPU0:
            vendorID = 0x8086
            deviceType = PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU
            deviceName = Intel Graphics
            memoryHeaps[0]:
                size = 8589934592 (8 GiB)
                MEMORY_HEAP_DEVICE_LOCAL_BIT
            memoryHeaps[1]:
                size = 17179869184
                flags = None
        """
        with patch("vulcaris.hardware.platform.system", return_value="Linux"), \
                patch("vulcaris.hardware._run_quiet", side_effect=[None, report]):
            devices = _detect_gpus()
        self.assertEqual(devices[0].vram_total_gb, 8)
        hw = replace(_mock_hw(8, 5), gpu_backend="vulkan", gpus=devices)
        plan = plan_execution(get_model("qwen2.5-coder-7b"), hw)
        self.assertLessEqual(plan.vram_allocated_gb + plan.ram_allocated_gb, 3.5)
        with tempfile.TemporaryDirectory() as td:
            device = Path(td) / "card1/device"
            device.mkdir(parents=True)
            for key, value in {"vendor": "0x1002", "device": "0x73ff",
                               "mem_info_vram_total": 8 << 30, "mem_info_vram_used": 2 << 30}.items():
                (device / key).write_text(str(value))
            gpu, = _linux_gpus("", Path(td))
            self.assertEqual((gpu.backend, gpu.vram_free_gb), ("vulkan", 6))
            (device / "vendor").write_text("0x1234")
            self.assertEqual(_linux_gpus("", Path(td)), [])

    def test_dense_spill_speed_scales_with_host_weights(self):
        hw = _mock_hw(8, 96)
        model = get_model("qwen2.5-coder-32b")
        small = plan_execution(model, hw)
        large = plan_execution(replace(model, size_gb=48), hw)
        self.assertEqual(small.tier_mode, large.tier_mode)
        self.assertEqual(large.tier_mode, "hybrid_gpu_ram")
        self.assertLess(float(large.estimated_speed.split("\u2013")[0]),
                        float(small.estimated_speed.split("\u2013")[0]))

    def test_kv_quant_and_tiered_ssd_plan(self) -> None:
        m32 = get_model("qwen2.5-coder-32b")
        m70 = get_model("llama-3.3-70b")
        assert m32 is not None and m70 is not None
        hw = _mock_hw(vram=16.0, ram_avail=32.0)
        self.assertLess(
            plan_execution(m32, hw, context_length=32768, kv_quant="q4_0").kv_cache_gb,
            plan_execution(m32, hw, context_length=32768, kv_quant="f16").kv_cache_gb,
        )
        p70 = plan_execution(m70, _mock_hw(vram=8.0, ram_avail=16.0, disk_free=200.0))
        self.assertEqual(p70.tier_mode, "tiered_gpu_ram_ssd")
        self.assertGreater(p70.ssd_mmap_gb, 0.0)

    def test_recommend_coding_and_vision(self) -> None:
        hw = _mock_hw(vram=16.0, ram_avail=40.0)
        rec_code = recommend_for_hardware(hw, workload="coding")
        rec_vis = recommend_for_hardware(hw, workload="vision")
        self.assertIn("coding", rec_code.model["capabilities"])
        self.assertIn("vision", rec_vis.model["capabilities"])
        self.assertGreater(rec_code.total_disk_needed_gb, rec_code.download_gb)

    def test_automatic_recommendations_balance_weights_context_and_placement(self) -> None:
        compact = recommend_for_hardware(_mock_hw(vram=6, ram_avail=24), runtime_profile="max_speed")
        higher_precision = recommend_for_hardware(_mock_hw(vram=8, ram_avail=24), runtime_profile="balanced")
        self.assertEqual(compact.model["quantization"], "Q3_K_M")
        self.assertEqual(higher_precision.model["quantization"], "Q5_K_M")
        self.assertEqual(compact.plan["tier_mode"], "gpu_only")

        q5 = get_model("qwen2.5-coder-7b-q5_k_m")
        moe = get_model("qwen3-30b-a3b")
        assert q5 is not None and moe is not None
        hw = _mock_hw(vram=7, ram_avail=24)
        self.assertEqual(plan_execution(q5, hw, context_length=16384).tier_mode, "hybrid_gpu_ram")
        optimized = plan_automatic(q5, hw)
        self.assertEqual(optimized.tier_mode, "gpu_only")
        self.assertEqual(optimized.recommended_context, 8192)
        self.assertNotIn("-ot", optimized.llama_server_args)
        hybrid = plan_automatic(moe, _mock_hw(vram=8, ram_avail=24))
        self.assertEqual(hybrid.tier_mode, "hybrid_gpu_ram")
        self.assertIn("-ot", hybrid.llama_server_args)

        no_disk = recommend_for_hardware(_mock_hw(vram=8, ram_avail=24, disk_free=1))
        self.assertFalse(no_disk.can_start)
        installed = replace(q5, local_path="installed.gguf")
        rec = recommend_for_hardware(_mock_hw(vram=8, ram_avail=24, disk_free=1), models=[installed])
        self.assertTrue(rec.can_start)
        self.assertEqual(rec.download_gb, 0)
        cpu = plan_automatic(q5, _mock_hw(vram=0, ram_avail=24))
        self.assertEqual((cpu.tier_mode, cpu.kv_quant), ("cpu_ram", "f16"))

    def test_min_spec_recommendations_for_low_end_pcs(self) -> None:
        for spec in load_catalog():
            self.assertRegex(spec.sha256 or "", r"^[0-9a-f]{64}$")
            if spec.mmproj_filename:
                self.assertRegex(spec.mmproj_sha256 or "", r"^[0-9a-f]{64}$")

        # 4 GB entry-level GPU: fits 3B coding and 3B vision models cleanly on GPU.
        gpu4 = _mock_hw(vram=4.0, ram_avail=10.0)
        rec_code_4g = recommend_for_hardware(gpu4, workload="coding")
        self.assertEqual(rec_code_4g.model["id"], "qwen2.5-coder-3b")
        self.assertEqual(rec_code_4g.plan["tier_mode"], "gpu_only")
        self.assertTrue(rec_code_4g.can_start)

        rec_vis_4g = recommend_for_hardware(gpu4, workload="vision")
        self.assertEqual(rec_vis_4g.model["id"], "qwen2.5-vl-3b")
        self.assertTrue(rec_vis_4g.can_start)

        # Basic CPU-only PC with 8 GB RAM (~5.5 GB available): picks ultra-light 1.5B for coding/chat.
        cpu_basic = _mock_hw(vram=0.0, ram_avail=5.5)
        rec_cpu = recommend_for_hardware(cpu_basic, workload="coding")
        self.assertEqual(rec_cpu.model["id"], "qwen2.5-coder-1.5b")
        self.assertEqual(rec_cpu.plan["tier_mode"], "cpu_ram")
        self.assertTrue(rec_cpu.can_start)

        rec_cpu_vis = recommend_for_hardware(cpu_basic, workload="vision")
        self.assertEqual(rec_cpu_vis.model["id"], "qwen2.5-vl-3b")
        self.assertEqual(rec_cpu_vis.plan["tier_mode"], "cpu_ram")
        self.assertTrue(rec_cpu_vis.can_start)

    def test_quality_default_and_opt_in_cache_profiles(self) -> None:
        model = get_model("qwen2.5-coder-7b")
        assert model is not None
        hw = _mock_hw(vram=8, ram_avail=24)
        rec = recommend_for_hardware(hw)
        self.assertEqual(rec.plan["kv_quant"], "f16")
        self.assertNotEqual(rec.model["quantization"], "Q3_K_M")
        quality = plan_automatic(model, hw, context_limit=16384, runtime_profile="quality")
        self.assertEqual((quality.recommended_context, quality.kv_quant), (16384, "f16"))
        self.assertEqual(plan_automatic(model, hw, runtime_profile="balanced").kv_quant, "q8_0")
        self.assertEqual(plan_automatic(model, hw, runtime_profile="max_speed").kv_quant, "q4_0")
        cpu = _mock_hw(vram=0, ram_avail=24)
        self.assertEqual(plan_automatic(model, cpu, runtime_profile="max_speed").kv_quant, "f16")

        with tempfile.TemporaryDirectory() as td:
            eng = BenchEngine(hardware=hw, config=BenchConfig(models_dir=td, kv_quant="q4_0"))
            status = eng.launch(model.id, automatic=True)
            self.assertEqual(status["runtime_profile"], "quality")
            self.assertEqual(status["active_plan"]["kv_quant"], "f16")
            status = eng.launch(model.id, runtime_profile="max_speed")
            self.assertEqual(status["active_plan"]["kv_quant"], "q4_0")

    def test_hardware_benchmark_changes_placement_only(self) -> None:
        model = get_model("qwen3-30b-a3b")
        assert model is not None
        hw = _mock_hw(vram=12, ram_avail=36)
        plan = plan_execution(model, hw, context_length=16384, kv_quant="f16")
        with tempfile.TemporaryDirectory() as td:
            engine = _PlacementBenchmarkEngine(hardware=hw, config=BenchConfig(models_dir=td))
            path = Path(td) / "model.gguf"
            candidate = engine._launch_command("llama-server", plan, path, None)
            engine.fit_margin_mib = 2048
            baseline = engine._launch_command("llama-server", plan, path, None)
        self.assertIn("-ot", candidate)
        self.assertNotIn("-ot", baseline)
        self.assertEqual(baseline[baseline.index("-ngl") + 1], "auto")
        self.assertEqual(baseline[-4:], ["--fit", "on", "--fit-target", "2048"])
        for flag in ("-m", "-c", "--cache-type-k", "--cache-type-v", "-np", "-t", "-fa"):
            self.assertEqual(baseline[baseline.index(flag) + 1], candidate[candidate.index(flag) + 1])
        self.assertIn("--no-context-shift", baseline)
        long_prompt = _probe_prompt(100)
        self.assertLess(long_prompt.index("LARK-2794"), long_prompt.index("CEDAR-6318"))
        self.assertGreater(len(_probe_prompt(200)), len(long_prompt))

    def test_moe_tensor_offload_and_oom_detection(self) -> None:
        moe = get_model("qwen3-30b-a3b")
        assert moe is not None and moe.is_moe
        p16 = plan_execution(moe, _mock_hw(vram=16.0, ram_avail=48.0), context_length=16384)
        self.assertEqual(p16.fit_label, "MoE Hybrid (GPU + RAM)")
        self.assertIsNotNone(p16.moe_offload_pattern)
        self.assertIn("-ot", p16.llama_server_args)
        self.assertIn("--jinja", p16.llama_server_args)
        self.assertIn("--cache-reuse", p16.llama_server_args)
        self.assertIn("256", p16.llama_server_args)
        self.assertIn("-np", p16.llama_server_args)
        self.assertIn("--alias", p16.llama_server_args)
        self.assertIn("999", p16.llama_server_args)

        sanitized = BenchEngine._sanitize_outbound_payload(
            {"messages": [{"role": "assistant", "content": None, "tool_calls": [{"id": "c1"}]}]}
        )
        self.assertTrue(sanitized["cache_prompt"])
        self.assertEqual(sanitized["messages"][0]["content"], "")

        p_full_cpu = plan_execution(moe, _mock_hw(vram=6.0, ram_avail=48.0), force_full_moe_cpu=True)
        self.assertEqual(p_full_cpu.moe_offload_pattern, r"\.ffn_.*_exps\.=CPU")

        self.assertTrue(is_oom_log(["ggml_backend_cuda_buffer_type_alloc_buffer: out of memory"]))
        self.assertFalse(is_oom_log(["llama-server listening on 127.0.0.1:4142"]))


class TestDownloaderAndSetupEngine(unittest.TestCase):
    def test_vision_model_includes_mmproj_artifact_and_pinned_sha256(self) -> None:
        catalog = load_catalog()
        self.assertGreaterEqual(len(catalog), 7)
        for m in catalog:
            self.assertIsNotNone(m.sha256, f"Missing sha256 for {m.id}")
            self.assertEqual(len(m.sha256 or ""), 64)
            if m.mmproj_filename:
                self.assertIsNotNone(m.mmproj_sha256, f"Missing mmproj_sha256 for {m.id}")
                self.assertEqual(len(m.mmproj_sha256 or ""), 64)
        vis = get_model("gemma-3-12b-vision")
        assert vis is not None
        arts = model_artifacts(vis)
        self.assertEqual(len(arts), 2)
        self.assertTrue(arts[1][0].startswith("mmproj-"))

    def test_corrupt_partial_recovery_416_and_delete(self) -> None:
        payload_bytes = b"GGUF_TEST_PAYLOAD_" * 4096
        expected_sha = hashlib.sha256(payload_bytes).hexdigest()

        class RangeHandler(BaseHTTPRequestHandler):
            def log_message(self, fmt: str, *args: object) -> None:
                return

            def do_GET(self) -> None:  # noqa: N802
                rng = self.headers.get("Range")
                if rng and rng.startswith("bytes="):
                    start = int(rng.split("=", 1)[1].split("-", 1)[0])
                    if start >= len(payload_bytes):
                        self.send_response(416)
                        self.end_headers()
                        return
                    chunk = payload_bytes[start:]
                    self.send_response(206)
                    self.send_header("Content-Length", str(len(chunk)))
                    self.end_headers()
                    self.wfile.write(chunk)
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(payload_bytes)))
                self.end_headers()
                self.wfile.write(payload_bytes)

        httpd = ThreadingHTTPServer(("127.0.0.1", 0), RangeHandler)
        port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            with tempfile.TemporaryDirectory() as td:
                dest = Path(td) / "test-model.gguf"
                part = dest.with_suffix(".gguf.part")

                # 1. Poisoned partial file -> must auto-discard, re-fetch from byte 0, and pass SHA-256
                part.write_bytes(b"CORRUPTED_HEADER_BYTES_0000000000")
                recovered = {"triggered": False}
                download_file(
                    f"http://127.0.0.1:{port}/test-model.gguf",
                    dest,
                    expected_sha256=expected_sha,
                    on_corrupt_recovered=lambda: recovered.__setitem__("triggered", True),
                )
                self.assertTrue(recovered["triggered"])
                self.assertTrue(dest.is_file())
                self.assertFalse(part.exists())
                self.assertTrue(verify_sha256(dest, expected_sha))

                # 2. Oversized .part triggering HTTP 416 -> must recover cleanly
                dest.unlink()
                part.write_bytes(payload_bytes + b"EXTRA_STALE_BYTES")
                download_file(
                    f"http://127.0.0.1:{port}/test-model.gguf",
                    dest,
                    expected_sha256=expected_sha,
                )
                self.assertTrue(verify_sha256(dest, expected_sha))

                # 3. DownloadManager delete_model_files cleans up weights and .part files
                m_spec = get_model("qwen2.5-coder-7b")
                assert m_spec is not None
                fake_gguf = Path(td) / m_spec.default_filename
                fake_part = Path(td) / f"{m_spec.default_filename}.part"
                fake_gguf.write_bytes(b"weights")
                fake_part.write_bytes(b"part")
                dm = DownloadManager(Path(td))
                del_res = dm.delete_model_files(m_spec)
                self.assertEqual(len(del_res["deleted_files"]), 2)
                self.assertFalse(fake_gguf.exists())
                self.assertFalse(fake_part.exists())
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_sha256_and_disk_preflight(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fp = Path(td) / "sample.bin"
            data = b"vulcaris-integrity-check"
            fp.write_bytes(data)
            digest = hashlib.sha256(data).hexdigest()
            self.assertTrue(verify_sha256(fp, digest))
            self.assertFalse(verify_sha256(fp, "0" * 64))
            ok, free_gb = check_disk_space(Path(td), 0.001)
            self.assertTrue(ok)
            self.assertGreater(free_gb, 0.0)

    def test_select_release_asset_cross_platform(self) -> None:
        fake_release = {
            "tag_name": "b9999",
            "assets": [
                {"name": "llama-b9999-bin-win-cuda-12.4-x64.zip", "browser_download_url": "https://example/cuda.zip", "size": 50_000_000},
                {"name": "llama-b9999-bin-win-vulkan-x64.zip", "browser_download_url": "https://example/vk.zip", "size": 30_000_000},
                {"name": "llama-b9999-bin-macos-arm64.tar.gz", "browser_download_url": "https://example/mac.tar.gz", "size": 25_000_000},
                {"name": "llama-b9999-bin-ubuntu-cuda-12.8-x64.tar.gz", "browser_download_url": "https://example/linux-cuda.tar.gz"},
                {"name": "llama-b9999-bin-ubuntu-vulkan-x64.tar.gz", "browser_download_url": "https://example/linux-vulkan.tar.gz"},
                {"name": "llama-b9999-bin-ubuntu-arm64.tar.gz", "browser_download_url": "https://example/linux-arm.tar.gz"},
                {"name": "llama-b9999-bin-ubuntu-x64.tar.gz", "browser_download_url": "https://example/lin.tar.gz", "size": 28_000_000},
            ],
        }
        win_cuda = select_release_asset(fake_release, "Windows", "AMD64", "cuda")
        self.assertIn("cuda", win_cuda.asset_name)
        win_vk = select_release_asset(fake_release, "Windows", "AMD64", "vulkan")
        self.assertIn("vulkan", win_vk.asset_name)
        mac = select_release_asset(fake_release, "Darwin", "arm64", "metal")
        self.assertIn("macos-arm64", mac.asset_name)
        lin = select_release_asset(fake_release, "Linux", "x86_64", "cpu")
        self.assertIn("ubuntu-x64", lin.asset_name)

        self.assertEqual(lin.backend, "cpu")
        self.assertEqual(select_release_asset(fake_release, "Linux", "aarch64", "cpu").backend, "cpu")
        self.assertEqual(select_release_asset(fake_release, "Linux", "x86_64", "cuda").backend, "cuda")
        self.assertEqual(select_release_asset(fake_release, "Linux", "x86_64", "vulkan").backend, "vulkan")

    def test_engine_archive_preserves_relative_library_alias(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            archive = root / "engine.tar.gz"
            with tarfile.open(archive, "w:gz") as bundle:
                for name in ("llama-server", "libllama.so.1.1.1"):
                    file = tarfile.TarInfo("bundle/" + name)
                    file.size = 4
                    bundle.addfile(file, io.BytesIO(b"test"))
                link = tarfile.TarInfo("bundle/libllama.so.1")
                link.type = tarfile.SYMTYPE
                link.linkname = "libllama.so.1.1.1"
                bundle.addfile(link)
            with patch.object(Path, "symlink_to", autospec=True) as symlink:
                executable = _extract_archive(archive, root / "bin")
            self.assertEqual(executable.read_bytes(), b"test")
            symlink.assert_called_once_with(root / "bin/libllama.so.1", "libllama.so.1.1.1")

    def test_failed_engine_startup_check_keeps_previous_installation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            install = Path(td) / "bin"
            install.mkdir()
            old = install / "llama-server.exe"
            old.write_bytes(b"known previous version")
            release = {"assets": [{
                "name": "llama-b9999-bin-win-cpu-x64.zip", "browser_download_url": "https://example/engine.zip",
            }]}

            def download(_asset, path, on_progress):
                self.assertTrue(callable(on_progress))
                with zipfile.ZipFile(path, "w") as archive:
                    archive.writestr("llama-server.exe", b"replacement")

            with (
                patch("vulcaris.setup_engine.platform.system", return_value="Windows"),
                patch("vulcaris.setup_engine.platform.machine", return_value="AMD64"),
                patch("vulcaris.setup_engine.fetch_latest_release", return_value=release),
                patch("vulcaris.setup_engine._download_asset", side_effect=download),
                patch("vulcaris.setup_engine._verify_engine", side_effect=RuntimeError("load failed")),
            ):
                with self.assertRaisesRegex(RuntimeError, "load failed"):
                    bootstrap_llama_server(_mock_hw(0, 16), target_bin_dir=install)
            self.assertEqual(old.read_bytes(), b"known previous version")


class TestServerDualApiAuthAndChats(unittest.TestCase):
    def test_streaming_tool_calls_chats_and_auth(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            models_d = Path(td) / "models"
            chats_d = Path(td) / "chats"
            models_d.mkdir()
            cfg = BenchConfig(models_dir=str(models_d), api_key="secret-key-123")
            engine = BenchEngine(hardware=_mock_hw(vram=16.0, ram_avail=32.0), config=cfg)
            server, _ = create_server(host="127.0.0.1", port=0, engine=engine, chats_root=chats_d)
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            auth_hdr = {"Content-Type": "application/json", "Authorization": "Bearer secret-key-123"}
            try:
                # 1. Control POST without auth must be rejected (401)
                unauth_req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/launch",
                    data=json.dumps({"model_id": "qwen2.5-coder-7b"}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(unauth_req)
                self.assertEqual(ctx.exception.code, 401)

                # 2. Anthropic SSE streaming with tool_use
                ant_stream = urllib.request.Request(
                    f"http://127.0.0.1:{port}/v1/messages",
                    data=json.dumps(
                        {
                            "model": "qwen2.5-coder-7b",
                            "stream": True,
                            "messages": [{"role": "user", "content": "check repo"}],
                            "tools": [
                                {
                                    "name": "repo_status",
                                    "description": "Check repo",
                                    "input_schema": {"type": "object", "properties": {"path": {"type": "string"}}},
                                }
                            ],
                        }
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json", "x-api-key": "secret-key-123"},
                    method="POST",
                )
                with urllib.request.urlopen(ant_stream) as r:
                    sse = r.read().decode("utf-8")
                    self.assertIn("event: message_start", sse)
                    self.assertIn('"type": "tool_use"', sse)
                    self.assertIn("event: message_stop", sse)

                # 3. Chat persistence round-trip
                save_req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/chats",
                    data=json.dumps(
                        {
                            "id": "session_1",
                            "model_id": "qwen2.5-coder-7b",
                            "messages": [{"role": "user", "content": "Hello Vulcaris"}],
                        }
                    ).encode("utf-8"),
                    headers=auth_hdr,
                    method="POST",
                )
                with urllib.request.urlopen(save_req) as r:
                    saved = json.loads(r.read().decode("utf-8"))
                    self.assertEqual(saved["title"], "Hello Vulcaris")

                with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/api/chats/session_1", headers=auth_hdr)) as r:
                    loaded = json.loads(r.read().decode("utf-8"))
                    self.assertEqual(len(loaded["messages"]), 1)

                # 4. Benchmark, live hardware telemetry fields, count_tokens, & verify-tools suite
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/hardware?refresh=1") as r:
                    hw_json = json.loads(r.read().decode("utf-8"))
                    self.assertIn("gpu_vram_free_gb", hw_json)
                    self.assertIn("gpu_vram_used_gb", hw_json)
                    self.assertIn("ram_used_gb", hw_json)

                ct_req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/v1/messages/count_tokens",
                    data=json.dumps({"model": "qwen2.5-coder-7b", "messages": [{"role": "user", "content": "count me"}]}).encode("utf-8"),
                    headers=auth_hdr,
                    method="POST",
                )
                with urllib.request.urlopen(ct_req) as r:
                    ct_json = json.loads(r.read().decode("utf-8"))
                    self.assertGreater(ct_json["input_tokens"], 0)

                ver_req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/verify-tools",
                    data=json.dumps({"model_id": "qwen2.5-coder-7b"}).encode("utf-8"),
                    headers=auth_hdr,
                    method="POST",
                )
                with urllib.request.urlopen(ver_req) as r:
                    ver_json = json.loads(r.read().decode("utf-8"))
                    self.assertTrue(ver_json["all_passed"])

                bench = run_benchmark(engine, "qwen2.5-coder-7b")
                self.assertEqual(len(bench["runs"]), 2)
                diag = build_redacted_diagnostics(engine)
                self.assertEqual(diag["config"]["api_key"], "***REDACTED***")
            finally:
                engine.stop()
                server.shutdown()
                server.server_close()


class TestFinderCalibrationAndCodingEval(unittest.TestCase):
    def test_finder_surfaces_measured_passed_and_failed_profiles(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            prof_dir = Path(td) / "profiles"
            hw = _mock_hw(vram=16.0, ram_avail=32.0)

            # Save a real measured failed run for 70B to ensure failures stay visible
            failed = LaunchProfile(
                schema_version="1.0.0",
                vulcaris_version="0.2.0",
                recorded_at_utc="2026-12-06T00:00:00Z",
                status="failed",
                backend_mode="llama-server",
                model_id="llama-3.3-70b",
                model_name="Llama 3.3 70B Instruct",
                quantization="Q4_K_M",
                download_gb=39.6,
                os_name=hw.os_name,
                gpu_name=hw.gpu_name,
                gpu_vram_gb=hw.gpu_vram_gb,
                gpu_backend="cuda",
                ram_total_gb=hw.ram_total_gb,
                context_length=8192,
                kv_quant="q8_0",
                gpu_layers=16,
                total_layers=80,
                moe_offload_pattern=None,
                cold_start_ms=4200.0,
                cold_ttft_ms=None,
                cold_tok_per_sec=None,
                warm_ttft_ms=None,
                warm_tok_per_sec=None,
                peak_vram_gb=15.8,
                peak_ram_gb=30.0,
                failure_reason="CUDA out of memory",
                recommended_adjustment="Lower context to 4096 and use Q4_0 KV cache.",
            )
            save_profile(failed, base_dir=prof_dir)

            res = query_hardware_finder(hw, profiles_root=prof_dir)
            by_id = {r["model_id"]: r for r in res["rows"]}
            self.assertEqual(by_id["llama-3.3-70b"]["status"], "failed")
            self.assertEqual(by_id["llama-3.3-70b"]["evidence_source"], "Matching hardware (origin unverified)")
            self.assertEqual(by_id["qwen2.5-coder-7b"]["evidence_source"], "Estimate (unmeasured)")

            # Custom machine query (8 GB VRAM) must report estimates cleanly
            custom = query_hardware_finder(hw, vram_gb=8.0, ram_gb=16.0, profiles_root=prof_dir)
            self.assertTrue(custom["target_hardware"]["custom_query"])

    def test_calibrate_and_eval_helpers(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            prof_dir = Path(td) / "profiles"
            eval_dir = Path(td) / "evals"
            cfg = BenchConfig(models_dir=td)
            eng = BenchEngine(hardware=_mock_hw(vram=16.0, ram_avail=32.0), config=cfg)
            try:
                profile, saved = calibrate_model(eng, "qwen2.5-coder-7b", profiles_root=prof_dir)
                self.assertEqual(profile.status, "passed")
                self.assertTrue(saved.is_file())
                self.assertEqual(profile.backend_mode, "demo")
                self.assertIsNone(profile.warm_tok_per_sec)

                code = extract_python_file("```python\ndef calculate_total(items):\n    return 0.0\n```")
                self.assertIsNotNone(code)
                rep, eval_file = run_coding_eval(eng, "qwen2.5-coder-7b", max_turns=1, evals_root=eval_dir)
                self.assertTrue(eval_file.is_file())
                self.assertFalse(rep["baseline_passed"])
            finally:
                eng.stop()


if __name__ == "__main__":
    unittest.main()


class WindowsGpuMemoryTests(unittest.TestCase):
    def test_registry_size_replaces_the_4_gib_adapter_ram_cap(self) -> None:
        from vulcaris.hardware import _parse_windows_gpus

        output = "\n".join([
            "CIM|AMD Radeon RX 7800 XT|4293918720",
            "CIM|Intel(R) UHD Graphics 770|1073741824",
            "CIM|Microsoft Basic Display Adapter|0",
            "REG|AMD Radeon RX 7800 XT|17163091968",
            "REG|Intel(R) UHD Graphics 770|134217728",
            "REG|Intel(R) Arc(TM) A770 Graphics|",
            "garbage line",
        ])
        gpus = _parse_windows_gpus(output)
        self.assertEqual([g.name for g in gpus], ["AMD Radeon RX 7800 XT", "Intel(R) UHD Graphics 770"])
        self.assertEqual(gpus[0].vram_total_gb, 16.0)
        self.assertEqual(gpus[0].backend, "vulkan")
        self.assertEqual(gpus[1].vram_total_gb, 1.0)

    def test_adapter_ram_is_used_when_the_registry_is_unavailable(self) -> None:
        from vulcaris.hardware import _parse_windows_gpus

        gpus = _parse_windows_gpus("CIM|Intel(R) Arc(TM) A380 Graphics|4293918720\n")
        self.assertEqual(gpus[0].vram_total_gb, 4.0)
        self.assertEqual(_parse_windows_gpus(""), ())


class SandboxCheckCommandTests(unittest.TestCase):
    def test_sandbox_check_exit_code_follows_the_isolation_boundary(self) -> None:
        import argparse
        import contextlib
        import io

        from vulcaris.cli import _cmd_sandbox_check
        from vulcaris.sandbox import IsolationStatus

        good = IsolationStatus(True, "windows-appcontainer", True, True, True, "ok")
        bad = IsolationStatus(False, "windows-appcontainer", False, False, False, "Unable to create process")
        for status, code in ((good, 0), (bad, 1)):
            with patch("vulcaris.sandbox.verify_isolation_boundary", return_value=status), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(_cmd_sandbox_check(argparse.Namespace(json=True)), code)
            self.assertEqual(json.loads(out.getvalue())["ok"], code == 0)


class PhysicalCoreAndHybridBatchTests(unittest.TestCase):
    def test_physical_core_parsers(self) -> None:
        from vulcaris.hardware import _parse_linux_physical_cores, _parse_windows_cpu_info

        name, cores = _parse_windows_cpu_info("AMD Ryzen 7 7800X3D 8-Core Processor|8\n")
        self.assertEqual(name, "AMD Ryzen 7 7800X3D 8-Core Processor")
        self.assertEqual(cores, 8)
        name2, cores2 = _parse_windows_cpu_info("Xeon A|12\nXeon B|12\n")
        self.assertEqual(name2, "Xeon A")
        self.assertEqual(cores2, 24)
        self.assertEqual(_parse_windows_cpu_info(""), (None, None))

        linux_smt = (
            "processor\t: 0\nphysical id\t: 0\ncore id\t: 0\n\n"
            "processor\t: 1\nphysical id\t: 0\ncore id\t: 1\n\n"
            "processor\t: 2\nphysical id\t: 0\ncore id\t: 0\n\n"
            "processor\t: 3\nphysical id\t: 0\ncore id\t: 1\n"
        )
        self.assertEqual(_parse_linux_physical_cores(linux_smt), 2)
        linux_fallback = "processor\t: 0\nphysical id\t: 0\ncpu cores\t: 6\n"
        self.assertEqual(_parse_linux_physical_cores(linux_fallback), 6)
        self.assertIsNone(_parse_linux_physical_cores("processor\t: 0\nmodel name\t: ARM\n"))

    def test_planner_uses_physical_cores_for_threads(self) -> None:
        model = get_model("qwen2.5-coder-7b")
        assert model is not None
        non_smt = replace(_mock_hw(vram=16.0, ram_avail=32.0), cpu_cores=10, cpu_physical_cores=10)
        plan_non_smt = plan_execution(model, non_smt, context_length=8192)
        self.assertEqual(plan_non_smt.llama_server_args[plan_non_smt.llama_server_args.index("-t") + 1], "10")

        smt = replace(_mock_hw(vram=16.0, ram_avail=32.0), cpu_cores=16, cpu_physical_cores=8)
        plan_smt = plan_execution(model, smt, context_length=8192)
        self.assertEqual(plan_smt.llama_server_args[plan_smt.llama_server_args.index("-t") + 1], "8")

        unknown = replace(_mock_hw(vram=16.0, ram_avail=32.0), cpu_cores=16, cpu_physical_cores=None)
        plan_unknown = plan_execution(model, unknown, context_length=8192)
        self.assertEqual(plan_unknown.llama_server_args[plan_unknown.llama_server_args.index("-t") + 1], "8")

    def test_planner_raises_batch_only_for_ram_spilling_hybrid_placements(self) -> None:
        hw16 = replace(_mock_hw(vram=16.0, ram_avail=48.0), cpu_cores=16, cpu_physical_cores=8)
        hw_cpu = replace(_mock_hw(vram=0.0, ram_avail=48.0), cpu_cores=16, cpu_physical_cores=8)
        coder7 = get_model("qwen2.5-coder-7b")
        moe30 = get_model("qwen3-30b-a3b")
        assert coder7 is not None and moe30 is not None

        # Full GPU: no raised batch flags
        full_gpu = plan_execution(coder7, hw16, context_length=16384, kv_quant="f16")
        self.assertEqual(full_gpu.tier_mode, "gpu_only")
        self.assertIsNone(full_gpu.batch_size)
        self.assertNotIn("-b", full_gpu.llama_server_args)
        self.assertNotIn("-ub", full_gpu.llama_server_args)

        # CPU-only: no raised batch flags
        cpu_only = plan_execution(coder7, hw_cpu, context_length=16384, kv_quant="f16")
        self.assertEqual(cpu_only.tier_mode, "cpu_ram")
        self.assertIsNone(cpu_only.batch_size)
        self.assertNotIn("-b", cpu_only.llama_server_args)

        # MoE hybrid: -b 2048 -ub 2048 with VRAM accounted for
        moe_hybrid = plan_execution(moe30, hw16, context_length=16384, kv_quant="f16")
        self.assertEqual(moe_hybrid.tier_mode, "hybrid_gpu_ram")
        self.assertEqual(moe_hybrid.batch_size, 2048)
        self.assertEqual(moe_hybrid.ubatch_size, 2048)
        self.assertEqual(moe_hybrid.llama_server_args[moe_hybrid.llama_server_args.index("-b") + 1], "2048")
        self.assertEqual(moe_hybrid.llama_server_args[moe_hybrid.llama_server_args.index("-ub") + 1], "2048")
        self.assertLessEqual(moe_hybrid.vram_allocated_gb, 14.8)

        # Dense partial offload: -b 2048 -ub 2048
        dense_hybrid = plan_execution(coder7, hw16, context_length=16384, kv_quant="f16", gpu_layers_override=18)
        self.assertEqual(dense_hybrid.tier_mode, "hybrid_gpu_ram")
        self.assertEqual(dense_hybrid.batch_size, 2048)
        self.assertIn("-b", dense_hybrid.llama_server_args)
        self.assertIn("-ub", dense_hybrid.llama_server_args)

        # Short context caps batch at context and skips when <= 512
        short_ctx = plan_execution(moe30, hw16, context_length=1024, kv_quant="f16")
        self.assertEqual(short_ctx.batch_size, 1024)
        tiny_ctx = plan_execution(moe30, hw16, context_length=512, kv_quant="f16")
        self.assertIsNone(tiny_ctx.batch_size)
        self.assertNotIn("-b", tiny_ctx.llama_server_args)
