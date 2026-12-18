"""Shared constants. Change them here, not inside the modules."""
HISTORY_MIN_DAYS = 120          # a medicine needs this much history to be forecast
SCALE_WINDOW = 90               # days used to scale each series
LAGS = (1, 2, 3, 7, 14, 21, 28)
HORIZONS = (7, 30)              # forecast totals shown in the app
SERVICE_Z = 1.65                # about 95 % service level
INTERVAL_Z = 1.28               # 80 % prediction range
COVER_DAYS = 14                 # order enough to cover this many days beyond lead time
AMBER_DAYS = 90                 # expiry band limits (days left)
RED_DAYS = 30
MIN_SHELF_ON_ARRIVAL = 30       # a transfer must still have this many days left on arrival
# Syntetos-Boylan demand classification cut-offs
ADI_CUT = 1.32
CV2_CUT = 0.49
