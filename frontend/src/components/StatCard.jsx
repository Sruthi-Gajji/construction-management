function StatCard({ title, value }) {
  return (
    <div className="stat-card">
      <div className="stat-top"><span>{title}</span></div>
      <h2>{value}</h2>
    </div>
  );
}

export default StatCard;