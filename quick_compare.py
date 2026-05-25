import json
import sys

files = sys.argv[1:]
if not files:
    print("Usage: python quick_compare.py file1.json file2.json ...")
    sys.exit(1)

results = []
for f in files:
    with open(f) as fp:
        data = json.load(fp)
        results.append({
            'name': data['experiment']['name'],
            'precision': data['metrics']['precision'],
            'recall': data['metrics']['recall'],
            'f1': data['metrics']['f1'],
            'FP': data['metrics']['confusion_matrix']['FP'],
            'FN': data['metrics']['confusion_matrix']['FN'],
            'total_cost': data['cost_metrics']['total_cost'],
            'news_article': data['rule_usage'].get('news_article', 0),
            'doc_host_legit': data['rule_usage'].get('doc_host_legit', 0)
        })

# Print header
print("\n" + "="*90)
print(f"{'Experiment':<25} {'Precision':<12} {'Recall':<10} {'F1':<10} {'FP':<6} {'FN':<6} {'Cost':<8} {'News':<6} {'DocHost':<8}")
print("="*90)

# Print rows
for r in results:
    print(f"{r['name']:<25} {r['precision']:<12.4f} {r['recall']:<10.4f} {r['f1']:<10.4f} {r['FP']:<6} {r['FN']:<6} ${r['total_cost']:<7.1f} {r['news_article']:<6} {r['doc_host_legit']:<8}")

print("="*90)

# Find best
best_cost = min(results, key=lambda x: x['total_cost'])
best_recall = max(results, key=lambda x: x['recall'])
best_f1 = max(results, key=lambda x: x['f1'])

print(f"\nBest Total Cost: {best_cost['name']} (${best_cost['total_cost']:.1f})")
print(f"Best Recall: {best_recall['name']} ({best_recall['recall']:.4f})")
print(f"Best F1: {best_f1['name']} ({best_f1['f1']:.4f})")