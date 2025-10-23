import pandas as pd

# Kish grid as DataFrame (from user-provided table)
kish_grid = pd.DataFrame([
    [1,2,2,4,3,6,5,4],
    [1,1,3,1,4,1,6,5],
    [1,2,1,2,5,2,7,6],
    [1,1,2,3,1,3,1,7],
    [1,2,3,4,2,4,2,8],
    [1,1,1,1,3,5,3,1],
    [1,2,2,2,4,6,4,2],
    [1,2,1,4,1,2,6,4],
    [1,1,2,1,2,3,7,5],
    [1,1,2,1,2,3,7,5]
], index=range(10), columns=range(1,9))

def get_kish_selection(last_digit, eligible_count):
    """
    Returns the selected respondent number from the Kish grid.
    last_digit: int (0-9)
    eligible_count: int (1-8)
    """
    # Clamp eligible_count to 1-8
    if eligible_count < 1:
        eligible_count = 1
    if eligible_count > 8:
        eligible_count = 8
    # Clamp last_digit to 0-9
    if last_digit < 0:
        last_digit = 0
    if last_digit > 9:
        last_digit = 9
    val = kish_grid.loc[last_digit, eligible_count]
    # Ensure the returned value is not greater than eligible_count
    if val > eligible_count:
        return eligible_count
    return val 