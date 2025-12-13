# How to Contribute

## Add a New Agent

1. Create a new file in `agents/` (e.g., `toxicologist.py`)
2. Implement a function `evaluate_hypothesis(hypothesis: str) -> str`
3. Import it in `agent.py` and add to the main loop

## Validate a Hypothesis

Use the built-in TCGA validator or extend `tcga_validator.py`.

All contributions must be open, local, and scientifically honest.