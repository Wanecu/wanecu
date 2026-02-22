document.addEventListener("DOMContentLoaded", function() {
    const passwordFields = document.querySelectorAll("input[type='password']");

    passwordFields.forEach(field => {
        field.addEventListener("copy", function(e) {
            e.preventDefault();
        });

        field.addEventListener("paste", function(e) {
            e.preventDefault();
        });

        field.addEventListener("cut", function(e) {
            e.preventDefault();
        });
    });
});