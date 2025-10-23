import argparse
import sys
from cleaner import clean_and_validate
import io
import time
import pandas as pd
import tempfile
import os

# Optional: Streamlit GUI placeholder
try:
    import streamlit as st
    STREAMLIT_AVAILABLE = True
except ImportError:
    STREAMLIT_AVAILABLE = False

# --- Cache cleaning results for each uploaded file ---
if STREAMLIT_AVAILABLE:
    @st.cache_data(show_spinner=False)
    def cached_clean_and_validate(uploaded_file, _progress_callback=None):
        return clean_and_validate(uploaded_file, progress_callback=_progress_callback)

def main():
    parser = argparse.ArgumentParser(description='Election Commission Data Cleaner')
    parser.add_argument('--input', type=str, help='Input Excel file', required=False)
    parser.add_argument('--output', type=str, help='Output cleaned Excel file', required=False)
    args = parser.parse_args()

    if STREAMLIT_AVAILABLE and not (args.input and args.output):
        st.title('Election Commission Data Cleaner')
        uploaded_file = st.file_uploader('Upload Excel file', type=['xlsx'])
        if uploaded_file:
            start_time = time.time()
            progress_bar = st.progress(0, text="Cleaning in progress...")
            status_text = st.empty()
            def progress_callback(current, total, skipped=False, corrected=False):
                if skipped:
                    status_text.text(f"Row {current} skipped due to missing values")
                elif corrected:
                    status_text.text(f"Row {current} corrected and filled")
                else:
                    status_text.text(f"Processing row {current} of {total}")
                if current % 50 == 0 or current == total:
                    percent = int((current / total) * 100)
                    progress_bar.progress(percent, text=f"Cleaning row {current} of {total}")
            with st.spinner('Cleaning in progress...'):
                cleaned_df, error_log, enum_report, summary_report = cached_clean_and_validate(uploaded_file, _progress_callback=progress_callback)
            progress_bar.progress(100, text="Cleaning complete!")
            elapsed = time.time() - start_time
            st.success(f'Cleaning complete in {elapsed:.1f} seconds!')

            # Cleaned Data
            with tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx') as tmp_file:
                cleaned_df.to_excel(tmp_file.name, index=False)
                with open(tmp_file.name, 'rb') as f:
                    st.download_button(
                        'Download Cleaned Data',
                        f.read(),
                        file_name='cleaned_data.xlsx'
                    )
                os.unlink(tmp_file.name)

            # Error Log
            if error_log and len(error_log) > 0:
                with tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx') as tmp_file:
                    error_log.to_excel(tmp_file.name, index=False)
                    with open(tmp_file.name, 'rb') as f:
                        st.download_button(
                            'Download Error Log',
                            f.read(),
                            file_name='error_log.xlsx'
                        )
                    os.unlink(tmp_file.name)
            else:
                st.info("No errors to report - all data processed successfully!")

            # Enumerator Report (or Mismatch Report)
            if enum_report and len(enum_report) > 0:
                with tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx') as tmp_file:
                    enum_report.to_excel(tmp_file.name, index=False)
                    with open(tmp_file.name, 'rb') as f:
                        st.download_button(
                            'Download Enumerator Report',
                            f.read(),
                            file_name='enumerator_report.xlsx'
                        )
                    os.unlink(tmp_file.name)
            else:
                st.info("No enumerator report data available")

            # Summary Report
            if summary_report and isinstance(summary_report, dict):
                # Create a DataFrame from the summary statistics
                summary_df = pd.DataFrame([summary_report])
                with tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx') as tmp_file:
                    summary_df.to_excel(tmp_file.name, index=False)
                    with open(tmp_file.name, 'rb') as f:
                        st.download_button(
                            'Download Summary Report',
                            f.read(),
                            file_name='summary_report.xlsx'
                        )
                    os.unlink(tmp_file.name)
                
                # Display summary statistics
                st.subheader("Processing Summary")
                col1, col2, col3, col4 = st.columns(4)
                with col1:
                    st.metric("Exact Matches", summary_report.get('exact', 0))
                with col2:
                    st.metric("Fuzzy Matches", summary_report.get('fuzzy', 0))
                with col3:
                    st.metric("Location Matches", summary_report.get('location', 0))
                with col4:
                    st.metric("Total Processed", summary_report.get('total', 0))
            else:
                st.info("No summary report data available")
    elif args.input and args.output:
        clean_and_validate(args.input, args.output)
    else:
        print('Please provide --input and --output Excel files, or use the Streamlit GUI.')
        sys.exit(1)

if __name__ == '__main__':
    main() 