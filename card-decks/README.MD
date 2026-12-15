##CARD READER NOTE

To use the card reader, replace the PASSWORD below with your BATCH password, which
may be different from your USER login PASSWORD.

To change or set a BATCH PASSWORD needed for batch jobs, which printing is, log into
MUSIC/SP as USER $000, get to the GO prompt and do the following:

/vip on
codupd change $000 batchpw(newpw)               Where newpw is your new password


Don't Cut-n-Paste the below since it contains notes

/END
/ID CARDTST         $000000  010 500 000
/PASSWORD=newpw                                 <- Whatever your new password is
/INC REXX
say 'Hello from the Sim390 card reader!'
say 'Today is' date() 'and the time is' time()
/END


Also notice that the batch job has to have a line (card) at the beginning and end with
/END on that line. Otherwise it will not be run by MUSIC/SP
