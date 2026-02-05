#!/usr/bin/env python3
"""
Flask server for the Verifiable Procurement Web UI.

Endpoints
---------
GET /            Serves index.html
GET /scenarios   JSON list of demo scenarios
GET /run         SSE endpoint — streams one scenario's step events
GET /run-all     SSE endpoint — streams all 4 scenarios (presentation mode)

Start:
    python3 web/app.py          # from project root
"""

import json
import logging
import os
import sys

# Ensure the project root is on sys.path so `python.*` imports resolve.
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from flask import Flask, Response, jsonify, render_template, request

from python.pipeline import list_scenario_options, run_pipeline, run_all_scenarios

app = Flask(__name__, template_folder="templates")


# ── Routes ────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/scenarios")
def scenarios():
    return jsonify(list_scenario_options())


@app.route("/run", methods=["GET", "POST"])
def run():
    """SSE endpoint — single scenario."""
    scenario_idx = request.args.get("scenario", 0, type=int)
    if scenario_idx < 0 or scenario_idx > 3:
        return jsonify({"error": "scenario must be 0-3"}), 400
    prove = request.args.get("prove", 0, type=int)
    snow = request.args.get("snow", 0, type=int)

    def generate():
        try:
            for step_event in run_pipeline(
                scenario_idx=scenario_idx,
                prove=bool(prove),
                snow=bool(snow),
            ):
                payload = json.dumps(step_event)
                yield f"event: step\ndata: {payload}\n\n"

            yield f"event: done\ndata: {json.dumps({'status': 'complete'})}\n\n"
        except Exception as exc:
            error_payload = json.dumps({"error": str(exc)})
            yield f"event: error\ndata: {error_payload}\n\n"

    return Response(
        generate(),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.route("/run-all", methods=["GET", "POST"])
def run_all():
    """SSE endpoint — all 4 scenarios sequentially (presentation mode)."""
    prove = request.args.get("prove", 0, type=int)
    snow = request.args.get("snow", 0, type=int)

    def generate():
        try:
            for event in run_all_scenarios(
                prove=bool(prove),
                snow=bool(snow),
            ):
                event_type = event.get("type", "step")
                payload = json.dumps(event)
                yield f"event: {event_type}\ndata: {payload}\n\n"

            yield f"event: done\ndata: {json.dumps({'status': 'complete'})}\n\n"
        except Exception as exc:
            error_payload = json.dumps({"error": str(exc)})
            yield f"event: error\ndata: {error_payload}\n\n"

    return Response(
        generate(),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ── Main ──────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
    )
    app.run(
        host=os.environ.get("FLASK_HOST", "127.0.0.1"),
        port=int(os.environ.get("FLASK_PORT", "5001")),
        debug=os.environ.get("FLASK_DEBUG", "0").lower() in ("1", "true", "yes"),
    )
