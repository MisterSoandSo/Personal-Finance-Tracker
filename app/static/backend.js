let chart; // global chart instance

// ------------------ Load categories ------------------
async function loadCategories() {
  const res = await fetch("/api/categories");
  const data = await res.json();
  const cats = data.categories || [];

  const expCat = document.getElementById("expense-category");
  expCat.innerHTML = cats.map(c => `<option value="${c}">${c}</option>`).join("");

  return cats;
}

// ------------------ Load & render transactions ------------------
async function loadTransactions() {
  const res = await fetch("/api/transactions");
  const data = await res.json();

  // Apply filter
  const filter = document.getElementById("txn-filter").value;
  let filtered = data;

  if (filter === "latest") {
    filtered = [...data].reverse().slice(0, 10); // newest 10
  } else if (filter === "month") {
    const now = new Date();
    const month = now.getMonth();
    const year = now.getFullYear();
    filtered = data.filter(txn => {
      if (!txn.created_at) return false;
      const d = new Date(txn.created_at);
      return d.getMonth() === month && d.getFullYear() === year;
    });
  }

  // Render table
  const cats = await loadCategories();
  const tbody = document.getElementById("txn-body");
  tbody.innerHTML = "";

  filtered.forEach(txn => {
    const options = cats.map(c =>
      `<option value="${c}" ${c === txn.category ? "selected" : ""}>${c}</option>`
    ).join("");

    const row = `
      <tr>
        <td>${txn.created_at ? txn.created_at.split("T")[0] : ""}</td>
        <td>${txn.details}</td>
        <td>${Number(txn.amount).toFixed(2)}</td>
        <td>${txn.debit_credit}</td>
        <td>
          <select onchange="updateCategory(${txn.id}, this.value)">
            ${options}
          </select>
        </td>
      </tr>`;
    tbody.innerHTML += row;
  });

  // Update total
  const total = filtered.reduce((sum, txn) => sum + Number(txn.amount), 0);
  document.getElementById("txn-total").textContent = total.toFixed(2);

  // Update chart (with filtered set)
  updateChart(filtered);
}

// ------------------ Update chart ------------------
function updateChart(transactions) {
  const totals = {};
  transactions.forEach(t => {
    const cat = t.category || "Uncategorized";
    totals[cat] = (totals[cat] || 0) + Number(t.amount);
  });

  const ctx = document.getElementById("categoryChart").getContext("2d");
  if (chart) chart.destroy();
  chart = new Chart(ctx, {
    type: "pie",
    data: {
      labels: Object.keys(totals),
      datasets: [{
        data: Object.values(totals),
        backgroundColor: Object.keys(totals).map(
          () => "#" + Math.floor(Math.random()*16777215).toString(16)
        )
      }]
    },
    options: {
      plugins: { legend: { position: "bottom" } }
    }
  });
}

// ------------------ Update category ------------------
async function updateCategory(id, category) {
  const formData = new FormData();
  formData.append("id", id);
  formData.append("category", category);

  await fetch("/api/update_category", { method: "POST", body: formData });
  loadTransactions();
}

// ------------------ Form handlers ------------------
document.getElementById("uploadForm").addEventListener("submit", async (e) => {
  e.preventDefault();

  const fileInput = document.getElementById("fileInput");
  const cameraInput = document.getElementById("cameraInput");
  const file = fileInput.files[0] || cameraInput.files[0];

  if (!file) {
    alert("Please select or capture a file.");
    return;
  }

  const formData = new FormData();
  formData.append("file", file);

  const res = await fetch("/upload_file", { method: "POST", body: formData });
  if (res.ok) {
    alert("File uploaded ✅");
    loadTransactions();
  } else {
    alert("Upload failed ❌");
  }

  fileInput.value = "";
  cameraInput.value = "";
});

document.getElementById("expenseForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const formData = new FormData(e.target);

  const res = await fetch("/add_expense", { method: "POST", body: formData });
  if (res.ok) {
    alert("Expense added ✅");
    e.target.reset();
    loadTransactions();
  } else {
    alert("Add expense failed ❌");
  }
});

document.getElementById("categoryForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const formData = new FormData(e.target);

  const res = await fetch("/api/add_category", { method: "POST", body: formData });
  if (res.ok) {
    const data = await res.json();
    alert(`Category "${data.category}" added ✅`);
    e.target.reset();
    loadTransactions();
  } else {
    alert("Failed to add category ❌");
  }
});

// ------------------ Init ------------------
loadTransactions();