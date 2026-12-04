const fileInput = document.getElementById("customer-file");
const fileName = document.getElementById("file-name");
const uploadForm = document.getElementById("upload-form");
const uploadButton = document.getElementById("upload-button");
const dropzone = document.querySelector(".upload-dropzone");

if (fileInput && fileName) {
  fileInput.addEventListener("change", () => {
    fileName.textContent = fileInput.files.length
      ? fileInput.files[0].name
      : "Choose a CSV file or drop it here";
  });
}

if (fileInput && dropzone) {
  dropzone.addEventListener("dragover", (event) => {
    event.preventDefault();
    dropzone.classList.add("is-dragging");
  });

  dropzone.addEventListener("dragleave", () => {
    dropzone.classList.remove("is-dragging");
  });

  dropzone.addEventListener("drop", (event) => {
    event.preventDefault();
    dropzone.classList.remove("is-dragging");
    if (event.dataTransfer.files.length) {
      fileInput.files = event.dataTransfer.files;
      fileInput.dispatchEvent(new Event("change", { bubbles: true }));
    }
  });
}

if (uploadForm && uploadButton) {
  uploadForm.addEventListener("submit", () => {
    if (uploadForm.reportValidity()) {
      uploadButton.disabled = true;
      uploadButton.querySelector("span").textContent = "Processing...";
    }
  });
}
