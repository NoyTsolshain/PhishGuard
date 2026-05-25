#!/usr/bin/env python3
import sys, time, torch, csv, argparse, random, numpy as np
from pathlib import Path
from transformers import XLMRobertaTokenizer, XLMRobertaForSequenceClassification

p = argparse.ArgumentParser(description="Benchmark model latency with realistic email samples")
p.add_argument("model_dir", type=Path, help="Model directory")
p.add_argument("--iters", type=int, default=10, help="Number of iterations (default 10)")
p.add_argument("--batch_size", type=int, default=32, help="Batch size (default 32)")
p.add_argument("--samples_csv", type=Path, default=None,
               help="CSV with real emails (text,label) for realistic benchmarking")
p.add_argument("--device", default="cpu", help="Device: cpu or cuda (default cpu)")
args = p.parse_args()

print(f"Loading model from {args.model_dir}...")
tok = XLMRobertaTokenizer.from_pretrained(args.model_dir)
mdl = XLMRobertaForSequenceClassification.from_pretrained(args.model_dir).eval().to(args.device)

# Prepare test samples
if args.samples_csv and args.samples_csv.exists():
    # Use real email samples for realistic distribution
    print(f"Loading samples from {args.samples_csv}...")
    csv.field_size_limit(2**31 - 1)
    with args.samples_csv.open(encoding="utf8") as fh:
        all_texts = [row["text"] for row in csv.DictReader(fh)]

    # Randomly select batch_size samples
    if len(all_texts) >= args.batch_size:
        test_samples = random.sample(all_texts, args.batch_size)
    else:
        test_samples = all_texts * (args.batch_size // len(all_texts) + 1)
        test_samples = test_samples[:args.batch_size]
    print(f"Using {len(test_samples)} real email samples")
else:
    # Fallback: use diverse synthetic samples
    test_samples = [
        "שלום, עליך לאמת את חשבונך בלינק המצורף תוך 24 שעות.",
        "Hello, please verify your account within 24 hours by clicking this link.",
        "Your invoice is attached. Please review and confirm payment details.",
        "Meeting reminder: Team sync tomorrow at 10 AM. Please bring your reports.",
        "Security alert: Unusual activity detected on your account. Reset password immediately.",
        "Newsletter: Weekly updates from our company blog and product announcements.",
    ] * (args.batch_size // 6 + 1)
    test_samples = test_samples[:args.batch_size]
    print(f"Using {len(test_samples)} synthetic samples (use --samples_csv for realistic benchmarking)")

# Tokenize batch once
batch = tok(test_samples, return_tensors="pt", padding=True, truncation=True, max_length=512)
batch = {k: v.to(args.device) for k, v in batch.items()}

# Warmup
print("Warming up...")
with torch.no_grad():
    for _ in range(3):
        _ = mdl(**batch)

# Benchmark
print(f"Running {args.iters} iterations...")
times = []
with torch.no_grad():
    for _ in range(args.iters):
        t0 = time.time()
        _ = mdl(**batch)
        times.append(time.time() - t0)

times_np = np.array(times)
per_email_times = (times_np / args.batch_size) * 1000  # ms per email

print(f"\n=== Latency Benchmarks (batch_size={args.batch_size}, device={args.device}) ===")
print(f"Batch latency:")
print(f"  Mean:   {np.mean(times_np):.4f}s")
print(f"  Median: {np.median(times_np):.4f}s")
print(f"  p95:    {np.percentile(times_np, 95):.4f}s")
print(f"  p99:    {np.percentile(times_np, 99):.4f}s")
print(f"\nPer-email latency:")
print(f"  Mean:   {np.mean(per_email_times):.2f} ms")
print(f"  Median: {np.median(per_email_times):.2f} ms")
print(f"  p95:    {np.percentile(per_email_times, 95):.2f} ms")
print(f"  p99:    {np.percentile(per_email_times, 99):.2f} ms")
print(f"\nThroughput: {args.batch_size / np.mean(times_np):.1f} emails/sec")
