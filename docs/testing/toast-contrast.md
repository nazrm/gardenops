# Checking notification contrast

From the repository root, with Node 24, the locked frontend dependencies and a local Chromium available, run `node scripts/check_toast_contrast.cjs`. Set `CHROMIUM_PATH` to the installed browser executable if needed.

The offline check renders the actual toast component and stylesheet. It checks plain notifications, success and error messages, hover and keyboard focus in both themes. Each run requires axe to evaluate the text and actions. A partially transparent entrance can make legible text fail during a single frame, so the entrance animates only position. Action labels inherit the message color, with underline and outline cues for interaction.

This focused check complements the complete browser journeys. Source changes still require supervised review and the standard release checks.
