(() => {
  const form = document.querySelector('#plan-form');
  const image = document.querySelector('#plan-image');
  const fields = form.elements;
  const points = JSON.parse(fields.points.value);
  const button = action => form.querySelector('button[value="' + action + '"]');
  function refresh() {
    const option = fields.selected.selectedOptions[0];
    const newPoint = option.value === '-1';
    const changed = fields.number.value !== (option.dataset.number || '') ||
      fields.angle.value !== (option.dataset.angle || '');
    button('adjust').disabled = newPoint || !changed;
    button('remove').disabled = newPoint;
    button('save').disabled = !points.length || changed;
    fields.number.setCustomValidity(points.some((p, i) =>
      i !== Number(option.value) && p[2] !== null && p[2] === Number(fields.number.value))
      ? 'Diese Kameranummer ist bereits vergeben.' : '');
  }
  function select() {
    const option = fields.selected.selectedOptions[0];
    fields.number.value = option.dataset.number || '';
    fields.angle.value = option.dataset.angle || '';
    refresh();
  }
  fields.selected.addEventListener('change', select);
  fields.number.addEventListener('input', refresh);
  fields.angle.addEventListener('change', refresh);
  select();
  form.addEventListener('submit', event => {
    if (event.submitter === button('set') && !fields.x.value) event.preventDefault();
  });
  image.addEventListener('click', (event) => {
    const bounds = image.getBoundingClientRect();
    if (!bounds.width || !bounds.height || !form.reportValidity()) return;
    fields.x.value = Math.round(10000 * (event.clientX - bounds.left) / bounds.width);
    fields.y.value = Math.round(10000 * (event.clientY - bounds.top) / bounds.height);
    form.requestSubmit(button('set'));
  });
})();
