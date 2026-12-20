"""
The MTL WavePack's steps. Each module does one job and has no tkinter:

    inputs.py      read the MTL table (Excel), the revision, and the PI Builder CSV
    formatting.py  make both tables comparable (types, blanks, junk columns)
    filtering.py   keep only the rows that match the user's filter
    sorting.py     put rows into MTL order
    prepare.py     the formatting -> filter -> sort pipeline used by compare
    security.py    read and compare PI security strings
    compare.py     compare the two prepared tables
    append.py      update and insert PI Builder records into a COPY of the MTL
    download.py    import the current effective MTL from ManGo
    workbook.py    reads the MTL's Excel table from the file (openpyxl, no Excel)
    excel.py       writes the Append copy through Excel (xlwings), nothing else
"""
