import json
import glob as glob_module
import yaml
import csv
import os


def get_json(path):
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def collect_jsons(glob_path):
    files = sorted(glob_module.glob(glob_path))
    return [get_json(f) for f in files]


def get_yaml(path):
    with open(path, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)


def collect_yamls(glob_path):
    files = sorted(glob_module.glob(glob_path))
    return [get_yaml(f) for f in files]


def get_text(path):
    with open(path, 'r', encoding='utf-8') as f:
        return f.read()


def get_csv(path):
    with open(path, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        return list(reader)


def write_json(path, data):
    dir_name = os.path.dirname(path)
    if dir_name:
        os.makedirs(dir_name, exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=4, default=str)


def write_csv(path, array):
    if not array:
        return
    headers = list(array[0].keys())
    dir_name = os.path.dirname(path)
    if dir_name:
        os.makedirs(dir_name, exist_ok=True)
    with open(path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f, quoting=csv.QUOTE_ALL)
        writer.writerow(headers)
        for row in array:
            writer.writerow([str(row.get(h, '') or '') for h in headers])
