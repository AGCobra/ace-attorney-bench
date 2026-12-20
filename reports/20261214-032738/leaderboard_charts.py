"""Draw the two leaderboard charts from the replayed win counts."""
from html import escape


def model_name(model):
    vendor, slug = model.split("/")
    if vendor == "openai":
        family, name = slug.rsplit("-", 1)
        return f"{family.upper()} {name.title()}"
    return slug.replace("-", " ").title()


def chart(rows, metric):
    title, description = {
        "clean": ("0-shot", "Wins with zero penalties"),
        "solved": ("Game Mode", "All wins, including those with penalties"),
    }[metric]
    total, = {int(row["scored"]) for row in rows}
    models = {}
    for row in rows:
        scores = models.setdefault(model_name(row["model"]), {})
        scores[row["variant"]] = int(row[metric])
    order = sorted(models, key=lambda name: (-models[name]["main"], -models[name]["og"], name))
    height = 144 + len(order) * 48
    columns = (("main", "Renamed", 288, "#1C5AC9"), ("og", "Original", 662, "#08766E"))
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1040 {height}" width="1040" height="{height}"'
        ' role="img" aria-labelledby="title description">',
        f'<title id="title">Ace Attorney Bench · {title}</title>',
        f'<desc id="description">{description} on {total} questions per version at high reasoning effort.'
        ' Models are ranked by renamed win rate. All bars run from 0 to 100%.</desc>',
        f'<rect width="1040" height="{height}" fill="#FAFBFD"/>',
        '<g font-family="Arial, Helvetica, sans-serif" fill="#14243D" font-size="19">',
        f'<text x="32" y="45" font-size="29" font-weight="700">{title}</text>',
        f'<text x="32" y="74" font-size="17" fill="#445672">{description}</text>',
        '<text x="1008" y="42" text-anchor="end" font-weight="700">Ace Attorney Bench</text>',
        f'<text x="1008" y="74" text-anchor="end" font-size="17" fill="#445672">'
        f'{total} questions per version · High reasoning</text>',
        '<text x="32" y="113" font-weight="700">Model</text>',
    ]
    for _, label, x, color in columns:
        svg.append(f'<text x="{x}" y="113" fill="{color}" font-weight="700">{label}</text>')
    for i, model in enumerate(order):
        y = 150 + 48 * i
        svg.append(f'<path d="M32 {y - 24}h976" stroke="#DCE3EF"/>')
        svg.append(f'<text x="32" y="{y + 7}" font-weight="600">{escape(model)}</text>')
        for variant, label, x, color in columns:
            wins = models[model][variant]
            rate = wins / total
            svg.extend([
                f'<g><title>{escape(model)} · {label} · {wins}/{total}</title>',
                f'<rect x="{x}" y="{y - 8}" width="244" height="16" rx="3" fill="#E3E9F2"/>',
                f'<rect x="{x}" y="{y - 8}" width="{244 * rate:.2f}" height="16" rx="3" fill="{color}"/>',
                f'<text x="{x + 346}" y="{y + 7}" text-anchor="end" font-weight="600">{rate:.2%}</text></g>',
            ])
    return "\n".join([*svg, "</g></svg>", ""])
