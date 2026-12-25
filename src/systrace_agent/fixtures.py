"""Realistic Linux & multi-OS forensic incident fixtures for reproducible benchmarking."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class IncidentFixture:
    id: str
    title: str
    user_prompt: str
    kernel_log: str
    storage_layout: str
    service_health: str
    config_files: dict[str, str]


def _make_noisy_journal(prefix: str, count: int, critical_events: list[tuple[int, str]]) -> str:
    """Generate realistic high-volume Linux journal/kernel logs with embedded critical faults."""
    lines: list[str] = []
    crit_map = dict(critical_events)
    for i in range(1, count + 1):
        ts = f"2026-12-25T14:{(i // 60) % 60:02d}:{i % 60:02d}.{100000 + i * 731:06d}Z"
        if i in crit_map:
            lines.append(f"{ts} {crit_map[i]}")
        elif i % 7 == 0:
            lines.append(
                f"{ts} workstation systemd[1]: Started NetworkManager-dispatcher.service - Network Manager Script Dispatcher Service (event={i}, rx_bytes={i * 4096}, tx_bytes={i * 1024})."
            )
        elif i % 5 == 0:
            lines.append(
                f"{ts} workstation kernel: [{120.0 + i * 0.42:8.6f}] i915 0000:00:02.0: [drm] Atomic commit flip_done on pipe A (seq={i}, vblank_us=16667, crtc=0)."
            )
        elif i % 3 == 0:
            lines.append(
                f"{ts} workstation dbus-daemon[892]: [system] Successfully activated service 'org.freedesktop.UPower' for uid=1000 (poll_cycle={i}, battery=98%, ac_online=true)."
            )
        else:
            lines.append(
                f"{ts} workstation {prefix}: [INFO] heartbeat tick={i} mem_avail_mb=2184 loadavg=0.42,0.38,0.31 cpu_temp_c=54 fan_rpm=2800"
            )
    return "\n".join(lines)


SCENARIOS: dict[str, IncidentFixture] = {
    "chromeos-sigill": IncidentFixture(
        id="chromeos-sigill",
        title="ChromeOS M126 Renderer SIGILL Crash Loop on Legacy Ivy Bridge CPU",
        user_prompt=(
            "Investigate why built-in ChromeOS apps (Chrome browser, YouTube, Gmail) crash immediately "
            "on launch while Crostini Firefox ESR works fine. Check kernel logs, CPU/storage state, "
            "service health, and `/etc/ld.so.preload` + `/etc/chrome_dev.conf`, then provide the exact "
            "root cause and fix."
        ),
        kernel_log=_make_noisy_journal(
            "kernel",
            360,
            [
                (
                    88,
                    "workstation kernel: [  156.912041] traps: chrome[16018] trap invalid opcode ip:55b8a42c9f14 sp:7ffd8a210c40 error:0 in chrome[55b8a1000000+9a20000]",
                ),
                (
                    89,
                    "workstation crash_reporter[16080]: [ERROR] Received crash notification for chrome[16018] sig 4 (SIGILL), user 1000 — faulting bytes: c4 e2 fb f6 c1 (VEX BMI2 MULX) / 66 0f 38 f6 (ADX ADCX)",
                ),
                (
                    174,
                    "workstation kernel: [  192.441810] traps: chrome[16082] trap invalid opcode ip:55b8a42c9f14 sp:7ffd9b100880 error:0 in chrome[55b8a1000000+9a20000]",
                ),
                (
                    175,
                    "workstation crash_reporter[16092]: [ERROR] Received crash notification for chrome[16082] sig 4 (SIGILL), user 1000 — BoringSSL Curve25519 TLS handshake aborted",
                ),
                (
                    260,
                    "workstation kernel: [  228.004122] CPU0: Intel(R) Core(TM) i3-3110M CPU @ 2.40GHz (Ivy Bridge, family 6, model 58) flags: sse4_2 avx f16c rdrand (NO aes, NO movbe, NO adx, NO bmi2)",
                ),
            ],
        ),
        storage_layout=(
            "NAME   MAJ:MIN RM   SIZE RO TYPE MOUNTPOINTS\n"
            "sda      8:0    0 465.8G  0 disk\n"
            "├─sda1   8:1    0   512M  0 part /boot/efi (vfat, clean)\n"
            "├─sda2   8:2    0   120G  0 part / (ext4, clean)\n"
            "└─sda7   8:7    0   100G  0 part /home/mosyans/ChromeOS/chromeos.img (loop0: ROOT-A ext2, STATE ext4)\n"
        ),
        service_health=(
            "UNIT                          LOAD   ACTIVE SUB     DESCRIPTION\n"
            "ui.service                    loaded active running ChromeOS UI session manager (14 renderer restarts in 60s)\n"
            "crash-reporter.service        loaded active running Crash Reporter Daemon (high SIGILL rate)\n"
            "arc-setup.service             loaded active running Android Container Setup\n"
            "crostini-termina.service      loaded active running Crostini Linux VM (healthy, x86-64-v1 baseline)\n"
        ),
        config_files={
            "/etc/ld.so.preload": "/usr/lib64/libaes_trap.so  # currently handles MOVBE & AES-NI only; missing ADX/BMI2/CLFLUSHOPT",
            "/etc/chrome_dev.conf": "--enable-features=VaapiVideoDecoder\n--use-gl=egl\n# Note: i965_drv_video.so not yet deployed to /usr/lib64/va/drivers/",
        },
    ),
    "ufs2-mount-panic": IncidentFixture(
        id="ufs2-mount-panic",
        title="FreeBSD 15.1 UFS2 Dirty Superblock & Cylinder Group Check-Hash Corruption",
        user_prompt=(
            "FreeBSD 15.1 failed to boot after a Linux cross-OS mount attempt on `/dev/sda4`. "
            "Investigate kernel logs, storage layout, service health, and `/etc/fstab` to identify "
            "why UFS2 refuses to mount and provide a safe recovery plan."
        ),
        kernel_log=_make_noisy_journal(
            "kernel",
            340,
            [
                (
                    112,
                    "workstation kernel: [  164.112004] ufs: /dev/sda4: UFS2 superblock fs_clean=0, fs_flags=0x00100000 (FS_SUJ enabled)",
                ),
                (
                    113,
                    "workstation kernel: [  164.112990] CRITICAL ufs_cg_verify: Cylinder Group 0 check-hash mismatch (expected 0x8f3a19c2, got 0x00000000) — stale non-CRC32C write detected",
                ),
                (
                    198,
                    "workstation kernel: [  201.884210] ERROR fsck_ufs: DUP ROOT INODE I=4098 overlaps CG 0 bitmap; mount_ufs aborted with EINTEGRITY (errno 97)",
                ),
            ],
        ),
        storage_layout=(
            "NAME   MAJ:MIN RM   SIZE RO TYPE FSTYPE LABEL       MOUNTPOINTS\n"
            "sda      8:0    0 465.8G  0 disk\n"
            "├─sda1   8:1    0   512M  0 part vfat   EFI         /boot/efi\n"
            "├─sda2   8:2    0   120G  0 part ext4   KaliRoot    /\n"
            "└─sda4   8:4    0    60G  0 part ufs    FreeBSD15   [UNMOUNTED - DIRTY / EINTEGRITY]\n"
        ),
        service_health=(
            "UNIT                    LOAD   ACTIVE SUB    DESCRIPTION\n"
            "unimountd.service       loaded active failed UniMount Cross-OS Storage Daemon (blocked unsafe UFS2 RW mount)\n"
            "systemd-udevd.service   loaded active running Rule-based Manager for Device Events\n"
        ),
        config_files={
            "/etc/fstab": "UUID=8f3a-19c2 /mnt/freebsd ufs ro,ufstype=ufs2,noauto 0 0",
            "/etc/unimount/policy.toml": "ufs2_allow_unsafe_rw = false\nufs2_require_crc32c = true\nufs2_reject_suj_rw = true",
        },
    ),
    "oom-swap-thrash": IncidentFixture(
        id="oom-swap-thrash",
        title="Linux Workstation Severe Swap Thrashing & Docker OOM Kill",
        user_prompt=(
            "This 4 GB RAM Linux workstation suddenly became unresponsive and a Docker service died. "
            "Inspect kernel logs, storage/swap layout, service health, and `/etc/sysctl.d/99-tune.conf` "
            "to diagnose the root cause and recommend exact fixes."
        ),
        kernel_log=_make_noisy_journal(
            "kernel",
            320,
            [
                (
                    140,
                    "workstation kernel: [  412.551203] Out of memory: Killed process 9412 (php-fpm) total-vm:2481920kB, anon-rss:1984320kB, file-rss:1204kB, oom_score_adj=0",
                ),
                (
                    141,
                    "workstation kernel: [  412.551890] oom_reaper: reaped process 9412 (php-fpm), now anon-rss:0kB",
                ),
                (
                    220,
                    "workstation kernel: [  445.102341] WARNING kswapd0: high swap thrashing detected (pgscan_direct=482190, swappiness=60, swap_used=1980MB/2048MB)",
                ),
            ],
        ),
        storage_layout=(
            "NAME   MAJ:MIN RM   SIZE RO TYPE MOUNTPOINTS\n"
            "sda2     8:2    0   120G  0 part / (ext4, 78% used)\n"
            "sda5     8:5    0     2G  0 part [SWAP] (97% full — 1.94G/2.0G used)\n"
        ),
        service_health=(
            "UNIT                      LOAD   ACTIVE SUB    DESCRIPTION\n"
            "docker.service            loaded active running Docker Application Container Engine (farmamedis_app exited 137 OOMKilled)\n"
            "ModemManager.service      loaded active running Modem Manager (idle, 48MB RSS)\n"
        ),
        config_files={
            "/etc/sysctl.d/99-tune.conf": "vm.swappiness=60\nvm.vfs_cache_pressure=100\n# No zram configured",
        },
    ),
}
