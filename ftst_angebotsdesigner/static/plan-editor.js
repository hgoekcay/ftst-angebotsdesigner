(() => {
  const form = document.querySelector('#plan-form');
  const image = document.querySelector('#plan-image');
  const fields = form.elements;
  fields.selected.addEventListener('change', () => {
    fields.number.value = fields.selected.selectedOptions[0].dataset.number || '';
  });
  image.addEventListener('click', (event) => {
    const bounds = image.getBoundingClientRect();
    fields.x.value = Math.round(10000 * (event.clientX - bounds.left) / bounds.width);
    fields.y.value = Math.round(10000 * (event.clientY - bounds.top) / bounds.height);
    form.requestSubmit(form.querySelector('[value="set"]'));
  });
})();
