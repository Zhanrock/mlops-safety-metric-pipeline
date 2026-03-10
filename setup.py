"""
Setup configuration for MLOps Safety Metric Validation Pipeline.
"""

from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as f:
    long_description = f.read()

with open("requirements.txt", "r") as f:
    requirements = [
        line.strip()
        for line in f
        if line.strip() and not line.startswith("#")
    ]

setup(
    name="mlops-safety-pipeline",
    version="1.0.0",
    author="Safety AI Team",
    description="Automated MLOps pipeline for AI safety metric validation with CI/CD integration",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/your-org/mlops-safety-pipeline",
    packages=find_packages(exclude=["tests*"]),
    python_requires=">=3.9",
    install_requires=requirements,
    entry_points={
        "console_scripts": [
            "safety-validate=src.pipeline.runner:main",
        ],
    },
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "Topic :: Scientific/Engineering :: Artificial Intelligence",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
    ],
    include_package_data=True,
    package_data={
        "": ["configs/*.yaml"],
    },
)
