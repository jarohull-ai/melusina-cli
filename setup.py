from setuptools import setup, find_packages

setup(
    name="melusina-cli",
    version="0.1.0",
    description="MELUSINA — JFP-Core-v1 command-line interface",
    author="Jarosław Andrzej Kuchta",
    packages=find_packages(),
    python_requires=">=3.10",
    install_requires=[
        "click>=8.0.0",
        "rich>=13.0.0",
        "huggingface_hub>=0.20.0",
        # torch / transformers / peft installed separately (ROCm build)
    ],
    entry_points={
        "console_scripts": [
            "melusina=melusina.cli:cli",
        ],
    },
)
