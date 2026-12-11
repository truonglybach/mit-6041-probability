# MIT 6.041 Probability: self-study

My worked path through MIT 6.041, *Probabilistic Systems Analysis and Applied Probability*, using the free [OCW Scholar version (6.041SC, Fall 2013)](https://ocw.mit.edu/courses/6-041sc-probabilistic-systems-analysis-and-applied-probability-fall-2013/). Lectures are by Prof. John Tsitsiklis; the textbook is Bertsekas and Tsitsiklis, *Introduction to Probability*, 2nd edition.

I'm taking it as preparation for MITx 6.86x (Machine Learning with Python) and later MITx 6.419x. I'm auditing, not earning a credential, so this repo is the record of the work.

## What's here

| Folder / file | What it holds |
|---|---|
| [`notes/`](notes/) | One Markdown file per lecture, in my own words: the two or three ideas I'd explain to someone else. |
| [`exercises/`](exercises/) | A Jupyter notebook per week of worked solutions, each with a short NumPy simulation that checks an answer. |
| [`projects/`](projects/) | Small standalone projects that apply the material. Each project's README opens with the finding. |
| [`data/`](data/) | Public or synthetic data only, fetched by a download script. Raw data files are never committed. |
| [`reflections.md`](reflections.md) | A dated line or two each week on what clicked, what didn't, and how I used and checked Claude. |

## Progress

In the order I'm studying them. Checked when the notes, recitation problems and problem set are done.

**Unit I: Probability models and axioms**
- [ ] L1 Probability models and axioms
- [ ] L2 Conditioning and Bayes' rule
- [ ] L3 Independence
- [ ] L4 Counting

**Unit II: Discrete random variables**
- [ ] L5 Discrete random variables; PMFs; expectation
- [ ] L6 Discrete random variable examples; joint PMFs
- [ ] L7 Multiple discrete random variables: conditioning and independence
- [ ] Quiz 1 (timed self-test)

**Unit II continued: General random variables**
- [ ] L8 Continuous random variables
- [ ] L9 Multiple continuous random variables
- [ ] L10 Continuous Bayes' rule; derived distributions
- [ ] L11 Derived distributions; convolution; covariance and correlation
- [ ] L12 Iterated expectations; sum of a random number of random variables

**Unit III: Limit theorems**
- [ ] L19 Weak law of large numbers
- [ ] L20 Central limit theorem
- [ ] Quiz 2 (optional self-test)

**Unit IV: Inference**
- [ ] L21 Bayesian statistical inference I
- [ ] L22 Bayesian statistical inference II
- [ ] L23 Classical statistics I
- [ ] L24 Classical inference II

**Random processes (later, before 6.419x)**
- [ ] L13 to L15 Bernoulli and Poisson processes
- [ ] L16 to L18 Markov chains
- [ ] L25 Overview

## Running the notebooks

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
jupyter lab
```

## Ground rules

- No client or work data of any kind. Data here is public or synthetic.
- No copies of MIT's problem sets or solution PDFs. OCW material is licensed CC BY-NC-SA; I link to the course and cite problems by number instead of pasting them.
- Notes and solutions are my own work. Where I used Claude to check reasoning or code, `reflections.md` says how.
