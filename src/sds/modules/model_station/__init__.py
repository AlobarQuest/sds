"""The model station's check of the commands a model asks to run (D-163, rule 34).

Takes in: the commands a work allows, as `allowed_commands.AllowedCommands`, and one command a model
asked for, as the model sent it.
Gives out: allowed, with the command as a tuple of text; refused, in fixed words; or couldn't check,
in fixed words, for a command that isn't the landlord contract's shape. No answer repeats any
argument of the command asked for.

Called by: not yet; Make for Change.
"""
