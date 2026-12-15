"""The npm registry module: one read of a package's latest version from the public registry.

`reader.NpmRegistryReader` sends one GET for a package's latest version and gives the version, or
couldn't check with a reason. Intake's npm reporter (`sds.intake.npm_updates`) asks it.
"""
