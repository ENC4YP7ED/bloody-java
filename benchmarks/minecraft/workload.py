"""An isolated fixed-seed vanilla workload. No player saves or client files required."""
import json
from pathlib import Path

# Mojang metadata controls which pack directory and pack format each server reads.
PACKS = {"1.16.5": 6, "1.17.1": 7, "1.21.11": [94, 1], "26.4.1": [129, 0]}
WARMUP = 200
TICKS = 600
SPRINT = 2000
STANDS = 128
BLOCKS = 32 * 32
SEED = 675121629


def write(world, version):
    """Create the data pack before a world is generated. All later trials clone that world."""
    pack = world / "datapacks" / "jvmbench"
    fmt = PACKS[version]
    modern = isinstance(fmt, list)
    manifest = {"description": "Bloody Java fixed server workload"}
    if modern:
        manifest.update(min_format=fmt, max_format=fmt)
    else:
        manifest.update(pack_format=fmt)
    folder = "function" if modern else "functions"
    tags = pack / "data/minecraft/tags" / folder
    funcs = pack / "data/bj" / folder
    tags.mkdir(parents=True)
    funcs.mkdir(parents=True)
    (pack / "pack.mcmeta").write_text(json.dumps({"pack": manifest}))
    (tags / "tick.json").write_text(json.dumps({"values": ["bj:tick"]}))

    def function(name, commands):
        (funcs / (name + ".mcfunction")).write_text("\n".join(commands) + "\n")

    # Retain exactly four chunks at a fixed location even with zero players.
    function("prepare", [
        "scoreboard objectives add bj dummy",
        "scoreboard players set #active bj 0",
        "forceload add 0 0 31 31",
        "say BJ_PREPARED",
    ])
    function("spawn", [
        "kill @e[tag=bj_stand]",
        "fill 0 128 0 31 128 31 minecraft:dirt",
        *(f'summon minecraft:armor_stand {i % 16 * 2 + 0.5} 131 {i // 16 * 3 + 0.5} '
          '{Tags:["bj_stand"],NoGravity:1b,Invulnerable:1b}' for i in range(STANDS)),
        "function bj:count",
    ])
    function("count", [
        "scoreboard players set #size bj 0",
        "execute as @e[tag=bj_stand] run scoreboard players add #size bj 1",
        f"execute if score #size bj matches {STANDS} run say BJ_SPAWNED",
        f"execute unless score #size bj matches {STANDS} run say BJ_BAD_ENTITY_COUNT",
    ])
    phases = [("warm", WARMUP), ("measure", TICKS)]
    if modern:
        phases.append(("sprint", SPRINT))
    for key, value in phases:
        function(key, [
            "function bj:count",
            "scoreboard players set #ticks bj 0",
            "scoreboard players set #updates bj 0",
            "scoreboard players set #changes bj 0",
            "scoreboard players set #flip bj 0",
            f"scoreboard players set #limit bj {value}",
            "scoreboard players set #active bj 1",
            f"say BJ_{key.upper()}_BEGIN",
        ])
    function("tick", ["execute if score #active bj matches 1 run function bj:work"])
    function("work", [
        "scoreboard players set #changed bj 0",
        "execute if score #flip bj matches 0 store result score #changed bj run fill 0 128 0 31 128 31 minecraft:stone",
        "execute if score #flip bj matches 1 store result score #changed bj run fill 0 128 0 31 128 31 minecraft:dirt",
        "scoreboard players operation #changes bj += #changed bj",
        "scoreboard players add #flip bj 1",
        "execute if score #flip bj matches 2 run scoreboard players set #flip bj 0",
        "execute as @e[tag=bj_stand] at @s run teleport @s ~ ~ ~ ~10 ~",
        "execute as @e[tag=bj_stand] run scoreboard players add #updates bj 1",
        "scoreboard players add #ticks bj 1",
        "execute if score #ticks bj = #limit bj run function bj:done",
    ])
    function("done", [
        "scoreboard players set #active bj 0",
        *(f"execute if score #limit bj matches {n} if score #ticks bj matches {n} "
          f"if score #updates bj matches {STANDS * n} if score #changes bj matches {BLOCKS * n} "
          f"run say BJ_{key.upper()}_PASS"
          for key, n in phases),
        "say BJ_END",
    ])


def settings(path, version):
    terrain = {
        "biome": "minecraft:plains",
        "layers": [{"height": 1, "block": "minecraft:bedrock"},
                   {"height": 2, "block": "minecraft:dirt"},
                   {"height": 1, "block": "minecraft:grass_block"}],
    }
    if isinstance(PACKS[version], list):
        terrain["structure_overrides"] = []
    else:
        terrain["structures"] = {"structures": {}}
    config = {
        "generator-settings": json.dumps(terrain, separators=(",", ":")),
        "server-ip": "127.0.0.1", "server-port": 25565, "online-mode": "false",
        "white-list": "true", "enforce-secure-profile": "false", "enable-jmx-monitoring": "true",
        "enable-rcon": "false", "enable-query": "false", "enable-status": "true",
        "max-players": 1, "level-name": "world", "level-seed": SEED,
        "level-type": "minecraft:flat" if isinstance(PACKS[version], list) else "flat",
        "generate-structures": "false", "spawn-protection": 0, "spawn-monsters": "false",
        "spawn-animals": "false", "spawn-npcs": "false", "difficulty": "peaceful",
        "allow-nether": "false", "view-distance": 6, "simulation-distance": 6,
        "pause-when-empty-seconds": -1, "max-tick-time": -1, "sync-chunk-writes": "true",
        "motd": "Isolated JVM benchmark", "management-server-enabled": "false",
    }
    path.write_text("".join(f"{key}={value}\n" for key, value in config.items()))
