# Inbox for figures entered by hand

Upload a filled-in `../template.xlsx` or `../template.csv` here (**Add file → Upload files**, commit to `main`).
The **Import data** workflow checks every row and imports the file, then moves it to `../imported/`.

If a row is wrong, nothing is imported: the file stays here with `<file>.errors.txt` next to it. Fix the rows it
lists and upload the file again (same name), then delete the `.errors.txt` file if it is still there.

How to fill in the template: see "Entering figures by hand" in the README at the top of the repository.
