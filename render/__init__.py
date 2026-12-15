"""Kairos render: turn clips.json into phone-size (9:16) clip videos.

If faces.json is next to clips.json, the crop follows the main (largest) face, smoothed
over time. If understanding.json is there too, its shots are used so the crop jumps at a
cut instead of sliding across it. Without faces.json, or with no face in a clip, render
uses the fixed centre crop.
"""
