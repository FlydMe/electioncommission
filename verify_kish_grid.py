import pandas as pd
from kish_grid import kish_grid, get_kish_selection

def print_kish_grid():
    """Print the Kish grid table for verification"""
    print("Kish Grid Table:")
    print("Last digit →")
    print("Eligible ↓", end="")
    for i in range(10):
        print(f"  {i}", end="")
    print()
    
    for eligible in range(1, 9):
        print(f"   {eligible}   ", end="")
        for last_digit in range(10):
            selection = get_kish_selection(last_digit, eligible)
            print(f"  {selection}", end="")
        print()

def check_specific_cases():
    """Check specific cases that might be problematic"""
    print("\n" + "="*50)
    print("Checking specific Kish grid cases:")
    
    # Test cases for questionnaire ending in 1 with 2 eligible
    print(f"\nQuestionnaire ending in 1, 2 eligible: {get_kish_selection(1, 2)}")
    
    # Test cases for questionnaire ending in 9 with 2 eligible  
    print(f"Questionnaire ending in 9, 2 eligible: {get_kish_selection(9, 2)}")
    
    # Test cases for questionnaire ending in 0 with 2 eligible
    print(f"Questionnaire ending in 0, 2 eligible: {get_kish_selection(0, 2)}")

if __name__ == "__main__":
    print_kish_grid()
    check_specific_cases() 