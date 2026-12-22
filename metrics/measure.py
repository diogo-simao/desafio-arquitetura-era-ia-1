#!/usr/bin/env python3
"""Mede o acoplamento dos componentes de um pacote e desenha a Main Sequence.

    python3 metrics/measure.py app/helpdesk --name main

Grava metrics/results/<name>.csv e metrics/results/<name>.svg. Usa só a biblioteca padrão.

A régua (requisito 3 do enunciado):
- componente: cada módulo .py do pacote, com subpastas, menos os __init__.py;
- dependência: import, relativo ou absoluto, que resolve para outro componente;
- A: classes que herdam de typing.Protocol ou abc.ABC / total de classes do módulo;
- I = Ce / (Ce + Ca); D = |A + I - 1|; I e A valem 0 quando o denominador é 0.
"""

import argparse
import ast
import csv
from dataclasses import dataclass
from html import escape
from pathlib import Path

ABSTRACT_BASES = {"typing.Protocol", "abc.ABC"}
RESULTS = Path(__file__).parent / "results"


@dataclass(frozen=True)
class Metric:
    component: str
    ca: int
    ce: int
    abstractness: float

    @property
    def instability(self) -> float:
        total = self.ca + self.ce
        return self.ce / total if total else 0.0

    @property
    def distance(self) -> float:
        return abs(self.abstractness + self.instability - 1)

    @property
    def in_pain_zone(self) -> bool:
        return self.abstractness < 0.5 and self.instability < 0.5 and self.distance >= 0.5

    def row(self) -> list:
        return [self.component, self.ca, self.ce,
                *(f"{v:.2f}" for v in (self.instability, self.abstractness, self.distance))]


def load(package: Path) -> dict[str, tuple[Path, ast.Module]]:
    """Os componentes do pacote: nome com pontos -> (arquivo, árvore sintática)."""
    components = {}
    for file in sorted(package.rglob("*.py")):
        if file.name != "__init__.py":
            name = ".".join(file.relative_to(package).with_suffix("").parts)
            components[name] = (file, ast.parse(file.read_text(encoding="utf-8"), str(file)))
    return components


def dependencies(name: str, tree: ast.Module, root: str, known: set[str]) -> set[str]:
    """Os outros componentes que este importa, em qualquer ponto do arquivo."""
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.add(inside(alias.name, root))
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                parents = name.split(".")[:-1]
                climb = node.level - 1
                if climb > len(parents):
                    continue
                base = parents[:len(parents) - climb] + (node.module.split(".") if node.module else [])
            else:
                target = inside(node.module, root)
                if target is None:
                    continue
                base = target.split(".") if target else []
            found.add(".".join(base))                                     # from .modulo import Nome
            found.update(".".join([*base, a.name]) for a in node.names)   # from . import modulo
    return (found & known) - {name}


def inside(module: str, root: str) -> str | None:
    """'helpdesk.config' -> 'config'; None se o módulo é de fora do pacote."""
    if module == root:
        return ""
    return module.removeprefix(f"{root}.") if module.startswith(f"{root}.") else None


def abstractness(tree: ast.Module) -> float:
    aliases = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            aliases.update({a.asname or a.name: a.name for a in node.names})
        elif isinstance(node, ast.ImportFrom) and not node.level:
            aliases.update({a.asname or a.name: f"{node.module}.{a.name}" for a in node.names})

    def qualified(base: ast.expr) -> str:
        if isinstance(base, ast.Subscript):   # Protocol[T]
            base = base.value
        head, _, rest = ast.unparse(base).partition(".")
        return ".".join(filter(None, [aliases.get(head, head), rest]))

    classes = [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
    abstract = [c for c in classes if any(qualified(b) in ABSTRACT_BASES for b in c.bases)]
    return len(abstract) / len(classes) if classes else 0.0


def measure(package: Path) -> list[Metric]:
    components = load(package)
    uses = {name: dependencies(name, tree, package.name, set(components))
            for name, (_, tree) in components.items()}
    return [Metric(name, sum(name in targets for targets in uses.values()), len(uses[name]), abstractness(tree))
            for name, (_, tree) in components.items()]


def decimal(value: float, places: int = 2) -> str:
    return f"{value:.{places}f}".replace(".", ",")


def chart(metrics: list[Metric], title: str) -> str:
    """O gráfico A x I em SVG. Componentes no mesmo ponto dividem um rótulo."""
    left, top, size = 70, 60, 420

    def x(i: float) -> float:
        return left + i * size

    def y(a: float) -> float:
        return top + (1 - a) * size

    points: dict[tuple[float, float], list[Metric]] = {}
    for m in metrics:
        points.setdefault((round(m.instability, 2), round(m.abstractness, 2)), []).append(m)

    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 760 550" width="760" height="550" '
        'font-family="system-ui, sans-serif" font-size="12" fill="#1f2937">',
        '<rect width="760" height="550" fill="#ffffff"/>',
        f'<text x="{left}" y="30" font-size="17" font-weight="600">{escape(title)}</text>',
        f'<rect x="{x(0)}" y="{y(.5)}" width="{size / 2}" height="{size / 2}" fill="#fee2e2"/>',
        f'<text x="{x(0) + 8}" y="{y(0) - 18}" fill="#991b1b">zona de dor (D ≥ 0,5)</text>',
        f'<polygon points="{x(1)},{y(1)} {x(.5)},{y(1)} {x(1)},{y(.5)}" fill="#f3f4f6"/>',
        f'<text x="{x(1) - 8}" y="{y(1) + 18}" text-anchor="end" fill="#6b7280">zona de inutilidade</text>',
        # Na região A < 0,5 e I < 0,5, só o triângulo abaixo de A + I = 0,5 tem D >= 0,5.
        f'<polygon points="{x(0)},{y(.5)} {x(.5)},{y(.5)} {x(.5)},{y(0)}" fill="#ffffff"/>',
    ]
    for step in range(0, 11, 2):
        v = step / 10
        label = decimal(v, 1)
        parts += [
            f'<line x1="{x(v)}" y1="{y(0)}" x2="{x(v)}" y2="{y(1)}" stroke="#e5e7eb"/>',
            f'<line x1="{x(0)}" y1="{y(v)}" x2="{x(1)}" y2="{y(v)}" stroke="#e5e7eb"/>',
            f'<text x="{x(v)}" y="{y(0) + 26}" text-anchor="middle">{label}</text>',
            f'<text x="{x(0) - 16}" y="{y(v) + 4}" text-anchor="end">{label}</text>',
        ]
    parts += [
        f'<line x1="{x(0)}" y1="{y(1)}" x2="{x(1)}" y2="{y(0)}" stroke="#2563eb" stroke-width="2"/>',
        f'<text x="{x(.5) + 8}" y="{y(.5) - 8}" fill="#1d4ed8">Main Sequence (A + I = 1)</text>',
        f'<text x="{x(.5)}" y="{y(0) + 50}" text-anchor="middle" font-weight="600">Instabilidade (I)</text>',
        f'<text x="22" y="{y(.5)}" text-anchor="middle" font-weight="600" '
        f'transform="rotate(-90 22 {y(.5)})">Abstração (A)</text>',
    ]

    # Os rótulos ficam numa lista numerada ao lado, para nunca se sobreporem no gráfico.
    line = top + 8
    for number, ((i, a), group) in enumerate(sorted(points.items()), start=1):
        color = "#dc2626" if any(m.in_pain_zone for m in group) else "#111827"
        parts += [
            f'<circle cx="{x(i)}" cy="{y(a)}" r="10" fill="{color}" stroke="#ffffff" stroke-width="2"/>',
            f'<text x="{x(i)}" y="{y(a) + 4}" text-anchor="middle" fill="#ffffff" font-size="11" '
            f'font-weight="600">{number}</text>',
        ]
        for position, m in enumerate(group):
            prefix = f"{number}. " if position == 0 else ""
            parts.append(f'<text x="{520 if prefix else 536}" y="{line}" fill="{color}">{prefix}'
                         f'{escape(m.component)} (D = {decimal(m.distance)})</text>')
            line += 18
        line += 6
    return "\n".join([*parts, "</svg>", ""])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("package", type=Path, help="pasta app/helpdesk de qualquer checkout")
    parser.add_argument("--name", required=True, help="nome do resultado, ex.: v1-coupled")
    parser.add_argument("--out", type=Path, default=RESULTS, help="pasta de saída (padrão: metrics/results)")
    args = parser.parse_args()

    metrics = measure(args.package.resolve())
    args.out.mkdir(parents=True, exist_ok=True)
    with open(args.out / f"{args.name}.csv", "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["component", "ca", "ce", "i", "a", "d"])
        writer.writerows(m.row() for m in metrics)
    (args.out / f"{args.name}.svg").write_text(chart(metrics, f"Main Sequence: {args.name}"), encoding="utf-8")

    for m in metrics:
        print(*m.row(), "<- zona de dor" if m.in_pain_zone else "", sep="\t")


if __name__ == "__main__":
    main()
