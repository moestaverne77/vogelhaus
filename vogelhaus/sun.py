"""Sonnenaufgang/-untergang ohne Zusatzpaket (Sunrise-Equation, auf wenige Minuten genau) - fuer die Nachtpause der Erkennung."""
import math
from datetime import date


def sunrise_sunset(lat, lon, day):
    """-> (aufgang, untergang) als Unix-Zeit fuer das Datum `day` (datetime.date). (None, None) in Polarnacht/Polartag. lon: Osten positiv."""
    n = day.toordinal() - date(2000, 1, 1).toordinal()                             # Tage seit 1.1.2000 (mittags)
    j_star = n - lon / 360                                                         # mittlere Sonnenzeit am Ort
    m = (357.5291 + 0.98560028 * j_star) % 360                                     # mittlere Anomalie
    mr = math.radians(m)
    c = 1.9148 * math.sin(mr) + 0.0200 * math.sin(2 * mr) + 0.0003 * math.sin(3 * mr)
    lam = math.radians((m + c + 180 + 102.9372) % 360)                             # ekliptikale Laenge
    transit = 2451545.0 + j_star + 0.0053 * math.sin(mr) - 0.0069 * math.sin(2 * lam)   # Sonnenhoechststand (Julianisches Datum)
    decl = math.asin(math.sin(lam) * math.sin(math.radians(23.44)))
    cosw = (math.sin(math.radians(-0.833)) - math.sin(math.radians(lat)) * math.sin(decl)) / (math.cos(math.radians(lat)) * math.cos(decl))
    if cosw < -1 or cosw > 1:
        return None, None
    w = math.degrees(math.acos(cosw))
    to_unix = lambda jd: (jd - 2440587.5) * 86400
    return to_unix(transit - w / 360), to_unix(transit + w / 360)
