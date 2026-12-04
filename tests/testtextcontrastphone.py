# 6.63.0: the same text-contrast pass as testtextcontrast, at phone width (390 px), where lists and tables stack and
# long labels wrap. Every colour scheme, every main page.
import os
os.environ["SG_WIDTH"] = "390"
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "testtextcontrast.py")).read())
