## Card Reader Note

To use the card reader, replace the password in the sample deck below with your **batch password**. It may be different from your normal sign-on password.

### Setting or changing the batch password

Batch jobs (printing included) need a batch password. To set or change it, sign on to MUSIC/SP as `$000` (or whatever your login is IF you have VIP priveledges), get to the `*Go` prompt and enter:

```
/vip on
codupd change $000 batchpw(newpw)
```

Replace `newpw` with your new password.

> **Tip:** CODUPD stores the password in **capitals**, so type it in capitals on the card too (`/PASSWORD=NEWPW`). A lowercase password gives "incorrect password".

### Sample deck

```
/END
/ID CARDTST         $000000  010 500 000
/PASSWORD=NEWPW
/INC REXX
say 'Hello from the Sim390 card reader!'
say 'Today is' date() 'and the time is' time()
/END
```

On the `/PASSWORD=` card, put your own batch password in place of `NEWPW`.

> **Important:** The deck must start **and** end with a card that contains only `/END`. Without them, MUSIC/SP will not run the job.
