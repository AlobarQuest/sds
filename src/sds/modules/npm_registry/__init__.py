"""The npm registry module: a dependency's latest version, the advisory data for installed
dependencies, and a vulnerable one's fix, from the public registry.

`reader.NpmRegistryReader` sends one GET for a dependency's latest version and gives the version, or
couldn't check with a reason. Its `advisories` reads the registry's advisory data for one batch of
installed dependencies, and gives for each not vulnerable, vulnerable with the advisories, their
range, and how serious they are, or couldn't check. Its `fix` reads a vulnerable one's published
versions and gives the fix, or none (`advisories`). Intake's npm reporter (`sds.intake.npm_updates`)
asks it.
"""
