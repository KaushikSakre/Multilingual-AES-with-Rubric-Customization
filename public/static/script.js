// Converts structure JSON to markdown for admin preview
function structureToMarkdown(structure) {
    let md = '';

    structure.forEach((section, index) => {
        md += `### ${index + 1}. ${section.section} (${section.percentage}%)\n`;
        if (section.description) {
            md += `- ${section.description}\n`;
        }

        // Optional support for nested details or arguments
        if (section.details) {
            section.details.forEach(detail => {
                md += `- ${detail}\n`;
            });
        }

        if (section.arguments) {
            section.arguments.forEach(arg => {
                md += `#### ${arg.name} (${arg.weight}%)\n`;
                arg.details.forEach(detail => {
                    md += `- ${detail}\n`;
                });
            });
        }

        md += '\n';
    });

    return md.trim();
}


// DOM Elements
const generateBtn = document.getElementById("generate-btn");
const finalizeBtn = document.getElementById("finalize-structure");
const editBtn = document.getElementById("make-edit-btn");

const structureOutput = document.getElementById("structure-json");       // first structure (markdown)
const editInput = document.getElementById("edit-structure");             // optional edit input
const finalOutput = document.getElementById("final-structure");          // final JSON
const readablePreview = document.getElementById("final-structure-markdown"); // readable view

// Sends JSON and always resolves to { ok, data }, even when the server returns an error page.
async function postJSON(url, body) {
    try {
        const res = await fetch(url, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body)
        });
        const data = await res.json();
        return { ok: res.ok, data };
    } catch (err) {
        return { ok: false, data: { error: "Something went wrong. Please try again." } };
    }
}

// Shows a spinner on the button until the work finishes, and blocks double clicks.
function onClick(button, work) {
    button?.addEventListener("click", async () => {
        button.disabled = true;
        button.classList.add("is-loading");
        try {
            await work();
        } finally {
            button.disabled = false;
            button.classList.remove("is-loading");
        }
    });
}

function showStatus(message, isError = false) {
    const status = document.getElementById("finalize-status");
    status.textContent = message;
    status.classList.toggle("is-error", isError);
}

function readForm() {
    const value = id => document.getElementById(id).value.trim();
    return { topic: value("topic"), difficulty: value("difficulty"), standard: value("standard"), language: value("language") };
}

function showRubric(structure) {
    finalOutput.value = JSON.stringify(structure, null, 2);
    readablePreview.value = structureToMarkdown(structure);
    window.currentStructure = structure;
    showStatus("");
}

// Keep the preview in step with manual edits.
finalOutput?.addEventListener("input", () => {
    try {
        readablePreview.value = structureToMarkdown(JSON.parse(finalOutput.value));
        showStatus("");
    } catch (err) {
        showStatus("The rubric data is not valid yet.", true);
    }
});

// === GENERATE STRUCTURE ===
onClick(generateBtn, async () => {
    const details = readForm();
    if (!details.topic) return alert("Please enter an essay topic.");

    const { data } = await postJSON("/generate_structure", details);
    if (!data.structure) return alert(data.error || "Could not generate the rubric. Please try again.");

    structureOutput.value = JSON.stringify(data.structure, null, 2);
    showRubric(data.structure);
});

// === MAKE EDIT ===
onClick(editBtn, async () => {
    const suggestion = editInput.value.trim();
    if (!window.currentStructure) return alert("Generate a rubric first.");
    if (!suggestion) return alert("Describe the change you want.");

    let current;
    try {
        current = JSON.parse(finalOutput.value);
    } catch (err) {
        return alert("The rubric data is not valid. Check the Advanced section.");
    }

    const { data } = await postJSON("/api/make_edit", {
        original_structure: window.currentStructure,
        current_structure: current,
        suggested_edit: suggestion
    });
    if (!data.success) return alert("Could not apply the change: " + (data.error || "Please try again."));

    showRubric(data.updated_structure);
    editInput.value = "";
});

// === FINALIZE STRUCTURE ===
onClick(finalizeBtn, async () => {
    const details = readForm();
    if (!details.topic || !finalOutput.value.trim()) return showStatus("Enter a topic and generate a rubric first.", true);

    let structure;
    try {
        structure = JSON.parse(finalOutput.value);
    } catch (err) {
        return showStatus("The rubric data is not valid. Check the Advanced section.", true);
    }

    const { ok, data } = await postJSON("/finalize_structure", { ...details, structure });
    if (ok) showStatus("Saved. Students can now write on this topic.");
    else showStatus(data.error || "Could not save the rubric.", true);
});
