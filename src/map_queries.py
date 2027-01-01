"""Map operations on a grounded world. Use only labels and measured coordinates."""
import re

from scene import key


QUADRANTS = ("northeast", "northwest", "southeast", "southwest")
REGION = re.compile(r"(which (?:object|landmark) is|how many (?:objects|landmarks) are) "
                    r"(?:in |to )?(?:the )?(" + "|".join(QUADRANTS) + r") of (.+)")
TURNS = re.compile(r"how many (?:(left|right|total) )?turns (?:are there )?"
                   r"(?:in|on|along) (?:the )?(?:provided )?path"
                   r"(?: \(marked by (\w+)\))? from (.+?) to (.+)")
COMPASS = {"left": "west", "right": "east", "above": "north", "below": "south",
           "top right": "northeast", "bottom right": "southeast",
           "top left": "northwest", "bottom left": "southwest"}
ALIGNED = re.compile(r"is (.+?) (?:directly )?(?:to the )?(" + "|".join(COMPASS)
                     + r") (?:of )?(.+?)(?:, with no (?:vertical|horizontal) displacement)?")


def region(world, operation, quadrant, reference, options):
    center = world.bind(reference)
    if center is None:
        return None
    count = operation.startswith("how many")
    found = []
    for obj in world.objects.values():
        node = obj["id"]
        if node == center:
            continue
        vertical = world.direction(center, node, quadrant[:5])
        horizontal = world.direction(center, node, quadrant[5:])
        if vertical == horizontal == "yes":
            name = world.landmark(node)
            if name == node:
                name = obj["name"]
            if count or not options or name in options:
                found.append(name)
    if count:
        return str(len(found))
    if len(found) == 1:
        return found[0]


def abbreviation(noun):
    match = re.fullmatch(r".+ \((\w+)\)", noun)
    return match[1] if match else key(noun)


def turns(world, side, color, start, end):
    """Follow a single four-connected marked path in an integer unit grid."""
    a, b = world.bind(start), world.bind(end)
    if not a or not b or a == b or "path" not in world.legend:
        return None
    marker, fact = world.legend["path"]
    blocks = world.matches(marker)
    if not blocks or (color and any(obj.get("color") != color for obj in blocks)):
        return None
    positions = [tuple(obj["position"]) for obj in blocks]
    first, last = (tuple(world.objects[node]["position"]) for node in (a, b))
    remaining = set(positions + [last])
    if len(remaining) != len(positions)+1 or first in remaining:
        return None
    path = [first]
    directions = []
    while remaining:
        x, y = path[-1]
        next_steps = [(dx, dy) for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1))
                      if (x+dx, y+dy) in remaining]
        if len(next_steps) != 1 or path[-1] == last:
            return None
        dx, dy = next_steps[0]
        directions.append((dx, dy))
        path.append((x+dx, y+dy))
        remaining.remove(path[-1])
    # Positive cross product is clockwise because image y increases downward.
    changes = [x*v-y*u for (x, y), (u, v) in zip(directions, directions[1:])]
    sign = {"left": -1, "right": 1}.get(side)
    value = str(sum(c == sign if sign else c != 0 for c in changes))
    world.steps.append(dict(query=("turns", side or "total", start, end), path=path,
                            answer=value, proof=(fact, *(o["path"] for o in blocks))))
    return value
