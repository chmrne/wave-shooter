
from setuptools import setup

setup(
    name="WaveShooter",
    options={
        "build_apps": {
            "gui_apps": {
                "WaveShooter": "fps_game.py",
            },

            "icons": {
                "WaveShooter": [
                    "Assets/logo_fixed.png",
                ],
            },

            "platforms": [
                "win_amd64",
            ],

            "log_filename": "$USER_APPDATA/WaveShooter/output.log",

            "include_patterns": [
                "**/*.png",
                "**/*.jpg",
                "**/*.jpeg",
                "**/*.glb",
                "**/*.gltf",
                "**/*.egg",
                "**/*.bam",
                "**/*.wav",
                "**/*.mp3",
                "**/*.json",
            ],

            "plugins": [
                "pandagl",
                "p3openal_audio",
            ],
        }
    },
)
