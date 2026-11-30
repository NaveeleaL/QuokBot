# Startet QuokBot ohne Konsolenfenster (Doppelklick).
# Laeuft QuokBot schon, oeffnet sich nur die Oberflaeche.
import os
import runpy
import sys

ordner = os.path.dirname(os.path.abspath(__file__))
os.chdir(ordner)
sys.path.insert(0, ordner)
runpy.run_path(os.path.join(ordner, "quokbot.py"), run_name="__main__")
