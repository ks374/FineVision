"""Independent operator window. Reads the experiment's local preview file."""
import argparse
import json
from pathlib import Path
import tkinter as tk


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, required=True)
    args = parser.parse_args()
    root = tk.Tk()
    root.title("FineVision brightness | Operator")
    gaze = tk.Canvas(root, width=420, height=200, bg="#131923", highlightthickness=0)
    gaze.pack(anchor="w", padx=12, pady=8)
    summary = tk.StringVar(value=f"Waiting for {args.file}")
    tk.Label(root, textvariable=summary, justify="left", anchor="w",
             font=("Consolas", 11)).pack(fill="x", padx=12, pady=8)

    def render(state):
        gaze.delete("all")
        if "layout" in state:
            layout = state["layout"]
            width, height = layout["size"]
            scale = min(400/width, 180/height)
            gaze.create_rectangle(210-width*scale/2, 100-height*scale/2,
                                  210+width*scale/2, 100+height*scale/2,
                                  outline="#738098")

            def circle(point, radius, color, fill=""):
                x, y = 210 + point[0]*scale, 100 - point[1]*scale
                gaze.create_oval(x-radius, y-radius, x+radius, y+radius,
                                 outline=color, fill=fill)

            circle((0, 0), layout["fix_radius"]*scale, "#8e9db4")
            for side in ("left", "right"):
                circle(layout[side], layout["choice_radius"]*scale, "#8e9db4")
            if state["gaze"] is not None:
                circle(state["gaze"], 4, "#74efc2", "#74efc2")
        gaze.create_text(8, 8, anchor="nw", text=state["phase"], fill="white")
        lines = [f"{state['scope']} / {state['point']}   {state['mode']}   {state['status']}",
                 "Round   Ref   Test side  Choice  Gain(bits)   Outcome"]
        for row in state["rounds"]:
            lines.append(f"{row['number']:>5} {row['reference']:>5}"
                         f" {row['test_side']:>11} {row['choice'] or '-':>7}"
                         f" {row['selected_gain_bits']:>11.3f}   {row['outcome']}")
        if active := state["active"]:
            gains = active["gains_bits"]
            lines.append(f"Active {active['number']}: ref={active['reference']} "
                         f"test side={active['test_side']}")
            lines.append("Expected gain (bits): " + "  ".join(
                f"{level}={value:.3f}" for level, value in gains.items()))
        lines.extend(["", "MAP: " + ", ".join(map(str, state["map_levels"])),
                      "Posterior probability"])
        for level, mass in state["posterior"].items():
            lines.append(f"{level:>2}  {mass:6.1%}  " + "#" * round(mass * 35))
        summary.set("\n".join(lines))


    last_state = None

    def poll():
        nonlocal last_state
        try:
            state = json.loads(args.file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            root.after(100, poll)
            return
        if state != last_state:
            if last_state and "layout" in last_state and "layout" not in state:
                state["layout"] = last_state["layout"]
            render(state)
            last_state = state
        root.after(100, poll)

    poll()
    root.mainloop()


if __name__ == "__main__":
    main()
