# family-calendar
A manager for my complicated family calendar

## Update from the current month

Run `python app.py YEAR 0 USER --from-current-month` to replace events from the
first day of this month (Europe/Paris) through December. Past years are skipped
and future years are updated in full. Omit the flag for a full-year update,
or use a month number from 1 to 12 instead of 0 to replace just that month.

Overnight shifts and days off starting in an earlier month are kept. If a new
shift overlaps a preserved OFF block, the update stops before deleting events.

# technical

The project uses:
- A Google sheet to store a simple view of the personal annual agenda
- A Google database to store last update date
- A GitHub workflow to check daily if an update need to be done
- The final usage is an updated Google Calendar to have the updated agenda on the use phone.


# technical

Last run update 2025/05/04



    
    
    
    
    
    
    

    


    
    

    
    



    
    
    
    
    
    
    
    
    

    

    
    
    
    
    

    
    

    
    
    

    
    
    
    
    
