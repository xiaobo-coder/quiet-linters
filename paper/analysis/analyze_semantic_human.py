"""Summarize the independent human warning labels against each model on identical blinded items."""
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import sys

CATEGORIES = ("R", "S", "F", "U")


def load_model(path, keys):
    labels = {}
    for line in path.read_text().splitlines():
        fields = line.split()
        if len(fields) < 2 or fields[0] not in keys:
            continue
        item, label = fields[:2]
        if item in labels or label not in CATEGORIES:
            raise ValueError(f"Invalid or duplicate label for {item} in {path.name}")
        labels[item] = label
    if labels.keys() != keys.keys():
        raise ValueError(f"Model coverage differs from the audit key in {path.name}")
    return labels


def agreement(human, model):
    n = len(human)
    count = sum(human[k] == model[k] for k in human)
    a, b = Counter(human.values()), Counter(model.values())
    chance = sum(a[c]*b[c] for c in CATEGORIES)/(n*n)
    return {"agreements": count, "items": n,
            "kappa": round((count/n-chance)/(1-chance), 6) if chance < 1 else None,
            "confusion_human_then_model": {c: dict(Counter(model[k] for k in human if human[k] == c))
                                          for c in CATEGORIES}}


def landing_records(post):
    units = {(u["repo"], u["pr_id"]): u for u in json.loads((post/"survival/units.json").read_text())}
    traced = {}
    for line in (post/"landing/rows.jsonl").read_text().splitlines():
        row = json.loads(line)
        if row["status"] != "done":
            continue
        unit = units[row["repo"], row["pr_id"]]
        results = [t for t in row["items"] if t["type"] == "sup"]
        # run_landing emits suppression targets in input order. If a target was skipped,
        # the positional correspondence is ambiguous and this PR contributes no links.
        if [t["path"] for t in results] != [t["path"] for t in unit["targets"]]:
            continue
        for target, observed in zip(unit["targets"], results):
            key = (unit["repo"], unit["pr_id"], unit["head"], target["path"], target["line"])
            if key in traced:
                raise ValueError("Duplicate longitudinal target")
            traced[key] = observed
    return traced


def follow_up(human, keys, records, traced):
    by_label = defaultdict(Counter)
    possible = defaultdict(Counter)
    matched = landed = 0
    for item, label in human.items():
        r = records[keys[item]]
        key = (r["repo"], r["pr_id"], r["head"], r["file"], r["line"])
        observation = traced.get(key)
        status = "NO_MATCH"
        if observation is not None:
            matched += 1
            landed += int(observation["landed"])
            status = observation["h180"] if observation["landed"] else "NOT_LANDED"
        by_label[label][status] += 1
        if label == "R":
            possible[r["group"]][status] += 1
    return {"matched": matched, "landed": landed, "day180_by_human_label": dict(by_label),
            "possible_runtime_faults_by_group": dict(possible)}


def main(paper):
    post = paper/"posthoc"
    with (post/"semantic-human/labels.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    human_by_part = defaultdict(dict)
    for row in rows:
        part, item, label = row["part"], row["item"], row["human_label"]
        if part not in ("1", "2") or label not in CATEGORIES or item in human_by_part[part]:
            raise ValueError(f"Unexpected human label or repeated key at {part}/{item}")
        human_by_part[part][item] = label

    traced = landing_records(post)
    result, underlying = {}, []
    for part, folder in (("1", "semantic"), ("2", "deps")):
        source = post/folder
        keys = json.loads((source/"key.json").read_text())
        underlying.append(set(keys.values()))
        records = {r["id"]: r for r in json.loads((source/"sample.json").read_text())}
        human = human_by_part[part]
        if human.keys() != keys.keys():
            raise ValueError(f"Human ratings and blinded keys differ in part {part}")
        cells = defaultdict(Counter)
        for item, label in human.items():
            origin = records[keys[item]]
            cells[origin["group"]][label] += 1
        models = {name: load_model(source/f"labels_{name}.txt", keys) for name in ("codex", "claude")}
        result[folder] = {
            "longitudinal_link": follow_up(human, keys, records, traced),
            "items": len(human), "human_counts": dict(Counter(human.values())), "by_group": dict(cells),
            "human_vs_model": {m: agreement(human, labels) for m, labels in models.items()},
            "all_three_agree": sum(len({human[k], models["codex"][k], models["claude"][k]}) == 1 for k in keys),
        }
    result["underlying_lines_in_both_parts"] = len(underlying[0] & underlying[1])
    out = paper/"generated/semantic_human.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(result, sort_keys=True, indent=2)+"\n", encoding="utf8")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
